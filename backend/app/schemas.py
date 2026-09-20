from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field
Severity = Literal["small", "medium", "large"] | None
class VisionAnalysis(BaseModel):
    pothole_detected: bool
    confidence: int = Field(ge=0, le=100)
    severity: Severity = None
    description: str = Field(max_length=1000)
    reason: str = Field(default="", max_length=1000)
    evidence: str = Field(default="", max_length=1500)
    detections: list[dict] = Field(default_factory=list)
class LocationInput(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    captured_at: datetime | None = None
    address: str | None = Field(default=None, max_length=500)
class ComplaintGenerateRequest(LocationInput): detection_id: int
class DetectionOut(VisionAnalysis):
    id: int; image_url: str; created_at: str; requires_location: bool; can_create_complaint: bool
class ComplaintOut(BaseModel):
    id: int; complaint_number: str | None; detection_id: int; title: str; description: str
    latitude: float; longitude: float; address: str | None; status: str; created_at: str; submitted_at: str | None
