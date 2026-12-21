"""Supabase Storage wrapper for compressed Annotation Masks and PDF Reports."""

from __future__ import annotations

import logging
from pathlib import Path

from supabase import Client, create_client

logger = logging.getLogger(__name__)


class CloudStorageService:
    """Uploads and downloads clinical artifacts (masks, PDFs) from Supabase Storage."""

    def __init__(self, supabase_url: str, supabase_key: str, bucket: str) -> None:
        self.bucket = bucket
        self._client: Client | None = (
            create_client(supabase_url, supabase_key)
            if supabase_url and supabase_key
            else None
        )

    @property
    def is_configured(self) -> bool:
        return self._client is not None

    def upload_file(self, local_path: Path, remote_path: str, content_type: str = "application/octet-stream") -> str:
        if self._client is None:
            raise RuntimeError("Supabase Storage is not configured. Check SUPABASE_URL / SUPABASE_KEY in .env.")
        with local_path.open("rb") as f:
            self._client.storage.from_(self.bucket).upload(
                path=remote_path,
                file=f,
                file_options={"content-type": content_type, "upsert": "true"},
            )
        logger.info("Uploaded artifact to %s/%s", self.bucket, remote_path)
        return remote_path

    def download_file(self, remote_path: str, destination: Path) -> Path:
        if self._client is None:
            raise RuntimeError("Supabase Storage is not configured. Check SUPABASE_URL / SUPABASE_KEY in .env.")
        data = self._client.storage.from_(self.bucket).download(remote_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
        logger.info("Downloaded artifact %s/%s -> %s", self.bucket, remote_path, destination)
        return destination
