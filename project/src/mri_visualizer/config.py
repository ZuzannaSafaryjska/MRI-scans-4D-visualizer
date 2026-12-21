"""Application configuration loaded from environment variables / .env."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    database_url: str
    supabase_url: str
    supabase_key: str
    supabase_bucket: str
    app_data_dir: Path
    log_level: str
    autosave_interval_seconds: int
    audit_flush_interval_seconds: int

    @property
    def logs_dir(self) -> Path:
        return self.app_data_dir / "logs"

    @property
    def recovery_dir(self) -> Path:
        return self.app_data_dir / "recovery"

    def ensure_local_dirs(self) -> None:
        self.app_data_dir.mkdir(parents=True, exist_ok=True)
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self.recovery_dir.mkdir(parents=True, exist_ok=True)


def load_settings() -> Settings:
    app_data_raw = os.getenv("APP_DATA_DIR", "~/.mri4d")
    settings = Settings(
        database_url=os.getenv("DATABASE_URL", "sqlite:///./local_dev.db"),
        supabase_url=os.getenv("SUPABASE_URL", ""),
        supabase_key=os.getenv("SUPABASE_KEY", ""),
        supabase_bucket=os.getenv("SUPABASE_BUCKET", "clinical-artifacts"),
        app_data_dir=Path(app_data_raw).expanduser(),
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
        autosave_interval_seconds=int(os.getenv("AUTOSAVE_INTERVAL_SECONDS", "30")),
        audit_flush_interval_seconds=int(os.getenv("AUDIT_FLUSH_INTERVAL_SECONDS", "30")),
    )
    settings.ensure_local_dirs()
    return settings
