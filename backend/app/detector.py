import base64
import json
import logging

from .config import settings
from .schemas import VisionAnalysis

logger = logging.getLogger(__name__)

PROMPT = """
Analyze this image for a visible road pothole.

Return ONE JSON object only with these fields:

{
  "pothole_detected": boolean,
  "confidence": integer,
  "severity": "small" | "medium" | "large" | null,
  "description": string,
  "reason": string,
  "evidence": string,
  "detections": array
}

Rules:

1. A pothole requires a visible localized pavement collapse, depression,
   cavity, or hole in the road surface.

2. If the image shows a clear pothole:
   - pothole_detected = true
   - confidence = 0-100
   - severity = small, medium, or large
   - explain the visual evidence.

3. If the image does NOT contain a pothole:
   - pothole_detected = false
   - severity = null
   - explain why in reason.

4. DO NOT classify these as potholes:
   - faces
   - people
   - cars
   - motorcycles
   - bicycles
   - buildings
   - trees
   - laptops
   - phones
   - screens
   - shadows
   - stains
   - road markings
   - normal pavement
   - ordinary cracks without a localized depression
   - sidewalks
   - arbitrary objects

5. Be conservative. Only classify an image as a pothole when there is
   meaningful visual evidence of a localized road-surface depression or hole.

6. IMPORTANT:
   "evidence" MUST be returned as a STRING, not an array.

7. "detections" MUST be returned as an ARRAY.

Return JSON only. Do not include Markdown or additional text.
"""


class VisionServiceError(RuntimeError):
    def __init__(self, status_code: int, message: str):
        self.status_code = status_code
        super().__init__(message)


def analyze_image(content: bytes, mime: str) -> VisionAnalysis:
    # Demo mode is intentionally disabled for the real application.
    if settings.demo_mode:
        return VisionAnalysis(
            pothole_detected=False,
            confidence=0,
            severity=None,
            description=(
                "DEMO AI MODE cannot make a real visual assessment. "
                "Configure Groq for live detection."
            ),
            reason="Demo mode is enabled.",
            evidence="",
            detections=[],
        )

    # Verify Groq configuration.
    if not settings.groq_api_key:
        raise VisionServiceError(
            503,
            "GROQ_API_KEY is not configured on the backend.",
        )

    from groq import APIConnectionError, APIStatusError, Groq

    encoded = base64.b64encode(content).decode("utf-8")

    client = Groq(
        api_key=settings.groq_api_key
    )

    try:
        response = client.chat.completions.create(
            model=settings.groq_model,
            temperature=0,
            max_completion_tokens=800,
            response_format={
                "type": "json_object"
            },
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": PROMPT,
                        },
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": (
                                    f"data:{mime};base64,{encoded}"
                                )
                            },
                        },
                    ],
                }
            ],
        )

    except APIStatusError as error:
        logger.warning(
            "Groq vision request failed: status=%s type=%s",
            error.status_code,
            type(error).__name__,
        )

        if error.status_code == 429:
            raise VisionServiceError(
                429,
                (
                    "Groq vision service is rate limited or "
                    "quota is unavailable. Please retry shortly."
                ),
            ) from error

        if error.status_code == 401:
            raise VisionServiceError(
                502,
                (
                    "Groq vision authentication failed. "
                    "Check the backend configuration."
                ),
            ) from error

        raise VisionServiceError(
            502,
            "Vision service request failed. Please retry shortly.",
        ) from error

    except APIConnectionError as error:
        logger.warning(
            "Groq vision connection failed: %s",
            type(error).__name__,
        )

        raise VisionServiceError(
            503,
            "Vision service is unreachable. Please retry shortly.",
        ) from error

    # Extract the model response.
    try:
        raw_content = response.choices[0].message.content or "{}"
        payload = json.loads(raw_content)

    except (json.JSONDecodeError, TypeError, IndexError, AttributeError) as error:
        logger.exception(
            "Groq returned an invalid JSON response."
        )

        raise RuntimeError(
            "The vision service returned invalid JSON."
        ) from error

    # ---------------------------------------------------------
    # NORMALIZE GROQ RESPONSE
    # ---------------------------------------------------------
    #
    # Some vision models may return:
    #
    # "evidence": ["item 1", "item 2"]
    #
    # while our Pydantic schema expects:
    #
    # "evidence": "item 1; item 2"
    #
    # Normalize that before Pydantic validation.
    # ---------------------------------------------------------

    evidence = payload.get("evidence")

    if isinstance(evidence, list):
        payload["evidence"] = "; ".join(
            str(item).strip()
            for item in evidence
            if item is not None
        )

    elif evidence is None:
        payload["evidence"] = ""

    elif not isinstance(evidence, str):
        payload["evidence"] = str(evidence)

    # Make sure detections is an array.
    detections = payload.get("detections")

    if detections is None:
        payload["detections"] = []

    elif not isinstance(detections, list):
        payload["detections"] = [str(detections)]

    # Make sure reason exists.
    if not isinstance(payload.get("reason"), str):
        payload["reason"] = str(
            payload.get("reason") or ""
        )

    # Make sure description exists.
    if not isinstance(payload.get("description"), str):
        payload["description"] = str(
            payload.get("description") or ""
        )

    # Make sure confidence is an integer.
    try:
        payload["confidence"] = int(
            payload.get("confidence", 0)
        )
    except (TypeError, ValueError):
        payload["confidence"] = 0

    # Clamp confidence to 0-100.
    payload["confidence"] = max(
        0,
        min(100, payload["confidence"])
    )

    # ---------------------------------------------------------
    # PYDANTIC VALIDATION
    # ---------------------------------------------------------

    try:
        result = VisionAnalysis.model_validate(payload)

    except (ValueError, TypeError) as error:
        logger.exception(
            "Groq returned a structured response that "
            "does not match VisionAnalysis."
        )

        raise RuntimeError(
            "The vision service returned an invalid structured result."
        ) from error

    # A non-pothole must never have a severity.
    if not result.pothole_detected:
        result.severity = None

    logger.info(
        "Groq vision analysis succeeded: "
        "pothole_detected=%s confidence=%s severity=%s",
        result.pothole_detected,
        result.confidence,
        result.severity,
    )

    return result