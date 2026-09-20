import io
import logging
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from PIL import Image, UnidentifiedImageError

from .config import ROOT, settings
from .database import connection, initialize
from .detector import VisionServiceError, analyze_image
from .schemas import ComplaintGenerateRequest, ComplaintOut, DetectionOut
from . import complaint_service
from .gps_service import reverse_geocode


UPLOADS = ROOT / "uploads"
UPLOADS.mkdir(exist_ok=True)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app):
    initialize()
    yield


app = FastAPI(
    title="Pothole AI API",
    lifespan=lifespan,
)


# ============================================================
# CORS CONFIGURATION
# ============================================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5175",
        "http://127.0.0.1:5175",
        "https://pothole-ai-1.onrender.com",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============================================================
# STATIC UPLOADS
# ============================================================

app.mount(
    "/uploads",
    StaticFiles(directory=UPLOADS),
    name="uploads",
)


# ============================================================
# HELPER
# ============================================================

def out(row):
    x = dict(row)

    x["pothole_detected"] = bool(x["pothole_detected"])

    x["image_url"] = "/uploads/" + Path(
        x.pop("image_path")
    ).name

    x["requires_location"] = (
        x["pothole_detected"]
        and x["confidence"] >= settings.pothole_min_confidence
    )

    x["can_create_complaint"] = x["requires_location"]

    return x


# ============================================================
# HEALTH
# ============================================================

@app.get("/api/health")
def health():
    return {
        "ok": True,
        "demo_mode": settings.demo_mode,
        "model": settings.groq_model,
        "configured": bool(settings.groq_api_key),
        "provider": "groq",
    }


# ============================================================
# ANALYZE IMAGE
# ============================================================

@app.post(
    "/api/analyze",
    response_model=DetectionOut,
)
async def analyze(
    image: UploadFile = File(...),
):
    logger.info(
        "Analyze upload received: filename=%s content_type=%s",
        image.filename,
        image.content_type,
    )

    if image.content_type not in {
        "image/jpeg",
        "image/png",
        "image/webp",
    }:
        raise HTTPException(
            415,
            "Use JPEG, PNG, or WebP image files.",
        )

    raw = await image.read()

    logger.info(
        "Analyze image size: bytes=%s model=%s provider=groq",
        len(raw),
        settings.groq_model,
    )

    if not raw or len(raw) > settings.max_upload_bytes:
        raise HTTPException(
            413,
            "Image is empty or exceeds the upload limit.",
        )

    try:
        Image.open(
            io.BytesIO(raw)
        ).verify()

    except (
        UnidentifiedImageError,
        OSError,
    ):
        raise HTTPException(
            400,
            "Uploaded file is not a valid image.",
        )

    suffix = {
        "image/jpeg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
    }[image.content_type]

    saved = (
        UPLOADS / f"{uuid.uuid4().hex}{suffix}"
    )

    saved.write_bytes(raw)

    try:
        r = analyze_image(
            raw,
            image.content_type,
        )

    except VisionServiceError as error:
        saved.unlink(missing_ok=True)

        raise HTTPException(
            error.status_code,
            str(error),
        )

    except RuntimeError as error:
        logger.exception(
            "Analyze failed while parsing the vision response"
        )

        saved.unlink(missing_ok=True)

        raise HTTPException(
            502,
            "Vision service returned an invalid analysis response.",
        ) from error

    with connection() as con:
        cur = con.execute(
            """
            INSERT INTO detections(
                image_path,
                pothole_detected,
                confidence,
                severity,
                description,
                evidence
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                str(saved),
                r.pothole_detected,
                r.confidence,
                r.severity,
                r.description,
                r.evidence,
            ),
        )

        row = con.execute(
            "SELECT * FROM detections WHERE id=?",
            (cur.lastrowid,),
        ).fetchone()

    payload = out(row)

    logger.info(
        "Analyze completed: detection_id=%s pothole_detected=%s confidence=%s",
        payload["id"],
        payload["pothole_detected"],
        payload["confidence"],
    )

    return payload


# ============================================================
# DETECTIONS
# ============================================================

@app.get(
    "/api/detections",
    response_model=list[DetectionOut],
)
def detections():
    with connection() as con:
        return [
            out(r)
            for r in con.execute(
                "SELECT * FROM detections ORDER BY id DESC"
            )
        ]


@app.get(
    "/api/detections/{detection_id}",
    response_model=DetectionOut,
)
def detection(
    detection_id: int,
):
    with connection() as con:
        r = con.execute(
            "SELECT * FROM detections WHERE id=?",
            (detection_id,),
        ).fetchone()

    if not r:
        raise HTTPException(
            404,
            "Detection not found.",
        )

    return out(r)


# ============================================================
# COMPLAINT GENERATION
# ============================================================

@app.post(
    "/api/complaints/generate",
    response_model=ComplaintOut,
)
def create_complaint(
    data: ComplaintGenerateRequest,
):
    try:
        return complaint_service.generate(
            data.detection_id,
            data.latitude,
            data.longitude,
            data.address,
            data.captured_at,
        )

    except ValueError as e:
        raise HTTPException(
            404,
            str(e),
        )

    except PermissionError as e:
        raise HTTPException(
            409,
            str(e),
        )


# ============================================================
# COMPLAINT HISTORY
# ============================================================

@app.get(
    "/api/complaints",
    response_model=list[ComplaintOut],
)
def complaints():
    with connection() as con:
        return [
            dict(r)
            for r in con.execute(
                "SELECT * FROM complaints ORDER BY id DESC"
            )
        ]


# ============================================================
# MOCK COMPLAINT SUBMISSION
# ============================================================

@app.post(
    "/api/complaints/{complaint_id}/submit",
    response_model=ComplaintOut,
)
def submit(
    complaint_id: int,
):
    try:
        return complaint_service.submit(
            complaint_id
        )

    except LookupError as e:
        raise HTTPException(
            404,
            str(e),
        )


# ============================================================
# STATISTICS
# ============================================================

@app.get("/api/stats")
def stats():
    with connection() as con:
        return {
            "detections": con.execute(
                "SELECT count(*) FROM detections"
            ).fetchone()[0],

            "confirmed_potholes": con.execute(
                """
                SELECT count(*)
                FROM detections
                WHERE pothole_detected=1
                AND confidence>=?
                """,
                (
                    settings.pothole_min_confidence,
                ),
            ).fetchone()[0],

            "complaints": con.execute(
                "SELECT count(*) FROM complaints"
            ).fetchone()[0],
        }


# ============================================================
# REVERSE GEOCODING
# ============================================================

@app.get("/api/reverse-geocode")
async def address(
    latitude: float,
    longitude: float,
):
    if not -90 <= latitude <= 90:
        raise HTTPException(
            422,
            "Invalid coordinates.",
        )

    if not -180 <= longitude <= 180:
        raise HTTPException(
            422,
            "Invalid coordinates.",
        )

    return {
        "address": await reverse_geocode(
            latitude,
            longitude,
        )
    }