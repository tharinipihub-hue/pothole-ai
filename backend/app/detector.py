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

POTHOLE DEFINITION:

A pothole is a localized depression, cavity, hole, or pavement
collapse in a road surface.

There must be meaningful visual evidence that the suspected object
is actually a road-surface pothole.

Do not classify something as a pothole merely because it is dark,
round, irregular, wet, or near a road.

POTHOLE EVALUATION:

Evaluate:

1. Whether the suspected damage is actually on a road surface.
2. Whether there is a localized depression or cavity.
3. Whether broken, jagged, or irregular asphalt edges are visible.
4. Whether there is evidence of depth or pavement collapse.
5. Whether surrounding pavement damage supports the classification.
6. Whether there is another possible explanation such as:
   - puddle
   - shadow
   - stain
   - road marking
   - ordinary crack
   - dirt
   - reflection
   - object on the road
7. Whether the image is clear enough for reliable classification.

CONFIDENCE CALIBRATION:

Confidence represents visual certainty that the image contains
a pothole. It is NOT an arbitrary number.

95-100:
Extremely strong evidence. The pothole is unmistakable, clearly
located on a road, has an obvious cavity/depression and visible
pavement damage, with little plausible alternative explanation.

90-94:
Very strong evidence. The pothole is clearly visible but there
is a minor uncertainty caused by lighting, water, angle, distance,
partial obstruction, or image quality.

80-89:
Strong evidence. The image probably contains a pothole, but
one or more visual factors create noticeable uncertainty.

70-79:
Moderate evidence. There are characteristics consistent with a
pothole, but the visual evidence is not completely convincing.

60-69:
Weak but sufficient evidence. There is meaningful evidence
suggesting a pothole, but substantial uncertainty remains.

0-59:
Insufficient evidence to classify the image as a pothole.

IMPORTANT:

- Do NOT automatically return 98.
- Do NOT automatically return 99.
- Do NOT automatically return 95.
- Do NOT automatically return 90.
- Do NOT give every pothole image the same confidence.
- Compare the actual visual evidence in THIS image.
- Different images should receive different confidence when their
  visual evidence differs.
- Confidence must reflect visibility, clarity, road context,
  cavity/depression evidence, obstruction, lighting, water,
  image quality, and alternative explanations.

NON-POTHOLE RULE:

Do NOT classify these as potholes unless there is clear additional
evidence of a road-surface cavity:

- faces
- people
- cars
- motorcycles
- bicycles
- buildings
- trees
- laptops
- phones
- computer screens
- shadows
- stains
- puddles by themselves
- road markings
- normal pavement
- ordinary cracks without a localized depression
- sidewalks
- curbs
- rocks
- dirt
- leaves
- arbitrary objects
- image artifacts

A water-filled area by itself is NOT enough evidence of a pothole.

SEVERITY:

small:
Small localized road-surface cavity or depression.

medium:
Clearly noticeable pothole with moderate width, depth, or
surrounding pavement damage.

large:
Large or deep-looking cavity with substantial visible road-surface
damage.

Do not determine severity from confidence.

DESCRIPTION:

Briefly describe what is visibly present. Do not invent information.

REASON:

Briefly explain why the image was classified as a pothole or not.

EVIDENCE:

"evidence" MUST be a STRING.

Describe the specific visible evidence supporting the decision.

DETECTIONS:

"detections" MUST be an ARRAY.

It may contain descriptive information, but the application will
normalize this field before validation.

If there are no structured detections, return [].

FINAL RULES:

If pothole_detected is false:
- severity MUST be null.
- confidence should normally be below 60.

If pothole_detected is true:
- severity MUST be small, medium, or large.
- confidence MUST be at least 60.

Return JSON only.
Do not include Markdown.
Do not include additional text outside the JSON object.
"""


class VisionServiceError(RuntimeError):
    def __init__(self, status_code: int, message: str):
        self.status_code = status_code
        super().__init__(message)


def analyze_image(content: bytes, mime: str) -> VisionAnalysis:

    # ---------------------------------------------------------
    # DEMO MODE
    # ---------------------------------------------------------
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

    # ---------------------------------------------------------
    # GROQ CONFIGURATION
    # ---------------------------------------------------------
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

    # ---------------------------------------------------------
    # GROQ VISION REQUEST
    # ---------------------------------------------------------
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

    # ---------------------------------------------------------
    # PARSE MODEL RESPONSE
    # ---------------------------------------------------------
    try:
        raw_content = response.choices[0].message.content or "{}"
        payload = json.loads(raw_content)

    except (
        json.JSONDecodeError,
        TypeError,
        IndexError,
        AttributeError,
    ) as error:

        logger.exception(
            "Groq returned an invalid JSON response."
        )

        raise RuntimeError(
            "The vision service returned invalid JSON."
        ) from error

    # ---------------------------------------------------------
    # NORMALIZE EVIDENCE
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

    # ---------------------------------------------------------
    # NORMALIZE DETECTIONS
    # ---------------------------------------------------------
    #
    # Vision models sometimes return:
    #
    # [
    #   "localized road-surface cavity",
    #   "broken asphalt edges"
    # ]
    #
    # But VisionAnalysis expects detection objects/dictionaries.
    #
    # Since the current application does not use these individual
    # detection objects, discard non-dictionary entries safely.
    #
    # This prevents Pydantic from rejecting the complete analysis.
    # ---------------------------------------------------------

    detections = payload.get("detections")

    if not isinstance(detections, list):
        payload["detections"] = []

    else:
        structured_detections = [
            item
            for item in detections
            if isinstance(item, dict)
        ]

        payload["detections"] = structured_detections

    # ---------------------------------------------------------
    # NORMALIZE REASON
    # ---------------------------------------------------------
    if not isinstance(payload.get("reason"), str):
        payload["reason"] = str(
            payload.get("reason") or ""
        )

    # ---------------------------------------------------------
    # NORMALIZE DESCRIPTION
    # ---------------------------------------------------------
    if not isinstance(payload.get("description"), str):
        payload["description"] = str(
            payload.get("description") or ""
        )

    # ---------------------------------------------------------
    # NORMALIZE CONFIDENCE
    # ---------------------------------------------------------
    try:
        payload["confidence"] = int(
            payload.get("confidence", 0)
        )

    except (TypeError, ValueError):
        payload["confidence"] = 0

    payload["confidence"] = max(
        0,
        min(100, payload["confidence"])
    )

    # ---------------------------------------------------------
    # NORMALIZE POTHOLE FLAG
    # ---------------------------------------------------------
    pothole_value = payload.get("pothole_detected")

    if isinstance(pothole_value, str):
        payload["pothole_detected"] = (
            pothole_value.strip().lower()
            in {
                "true",
                "yes",
                "1",
                "pothole",
            }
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

    # ---------------------------------------------------------
    # CONSISTENCY
    # ---------------------------------------------------------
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
