from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict
ROOT = Path(__file__).resolve().parents[1]
class Settings(BaseSettings):
    groq_api_key: str | None = None
    groq_model: str = "qwen/qwen3.8-27b"
    demo_mode: bool = False
    pothole_min_confidence: int = 60
    database_url: str = "sqlite:///./data/pothole_ai.sqlite3"
    max_upload_bytes: int = 10_000_000
    cors_origins: str = "http://localhost:5173"
    cors_origin_regex: str = r"^http://(localhost|127\.0\.0\.1|192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[0-1])\.\d{1,3}\.\d{1,3})(?::\d+)?$"
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")
settings = Settings()
