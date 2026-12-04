"""Application configuration and environment settings."""

from __future__ import annotations

import os
import secrets
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
SAMPLE_AUDIO_DIR = DATA_DIR / "sample_audio"


class Settings(BaseModel):
    """Runtime settings configurable via environment variables."""

    app_name: str = "AI Voice Agent Safety & Invariant Verification Platform"
    app_version: str = "1.0.0"
    api_prefix: str = "/api/v1"

    database_url: str = Field(
        default_factory=lambda: os.getenv(
            "VASP_DATABASE_URL",
            f"sqlite:///{(DATA_DIR / 'safety_platform.db').as_posix()}",
        )
    )
    secret_key: str = os.getenv("VASP_SECRET_KEY") or secrets.token_urlsafe(32)
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 480
    local_demo_mode: bool = os.getenv("VASP_LOCAL_DEMO_MODE", "false").lower() == "true"

    # Upload limits & security
    max_upload_bytes: int = 25 * 1024 * 1024  # 25 MB
    allowed_audio_extensions: tuple[str, ...] = (".wav", ".mp3", ".ogg", ".flac", ".m4a")
    allowed_text_extensions: tuple[str, ...] = (".txt", ".json", ".csv")

    # Optional external integrations (honestly labeled when unconfigured)
    redis_url: Optional[str] = os.getenv("REDIS_URL")
    openai_api_key: Optional[str] = os.getenv("OPENAI_API_KEY")
    openai_model: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    enable_google_stt: bool = os.getenv("ENABLE_GOOGLE_STT", "false").lower() == "true"

    # Detection thresholds
    semantic_similarity_threshold: float = 0.42
    default_simulation_concurrency: int = 16


settings = Settings()

for directory in (DATA_DIR, UPLOAD_DIR, SAMPLE_AUDIO_DIR):
    directory.mkdir(parents=True, exist_ok=True)
