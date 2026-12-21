"""Batched and immediate Audit Trail writer to keep UI at >= 60 FPS (NFR4)."""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from mri_visualizer.data.database import Database
from mri_visualizer.data.models import AuditAction, AuditLog, utc_now

logger = logging.getLogger(__name__)


@dataclass
class PendingAuditEvent:
    user_id: str | None
    action: AuditAction
    details: dict[str, Any]
    created_at: datetime
    study_id: str | None = None
    mask_id: str | None = None


class AuditTrailService:
    """Queues high-frequency voxel edits in memory and flushes them in bulk to SQL."""

    def __init__(self, db: Database) -> None:
        self.db = db
        self._lock = threading.Lock()
        self._buffer: list[PendingAuditEvent] = []

    def record_immediate(
        self,
        action: AuditAction,
        user_id: str | None,
        details: dict[str, Any] | None = None,
        study_id: str | None = None,
        mask_id: str | None = None,
    ) -> None:
        """Immediately persist a critical clinical event (INGEST, SIGN_OFF, EXPORT, etc.)."""
        now = utc_now()
        with self.db.session() as session:
            session.add(
                AuditLog(
                    user_id=user_id,
                    study_id=study_id,
                    mask_id=mask_id,
                    action=action,
                    details_json=details or {},
                    created_at=now,
                )
            )
        logger.info("Audit event recorded action=%s user_id=%s study_id=%s", action.value, user_id, study_id)

    def enqueue_voxel_edit(
        self,
        user_id: str,
        study_id: str,
        mask_id: str | None,
        details: dict[str, Any],
    ) -> None:
        """Buffer high-frequency voxel modifications without blocking the Napari UI thread."""
        event = PendingAuditEvent(
            user_id=user_id,
            study_id=study_id,
            mask_id=mask_id,
            action=AuditAction.VOXEL_EDIT,
            details=details,
            created_at=utc_now(),
        )
        with self._lock:
            self._buffer.append(event)

    def flush(self) -> int:
        """Flush all buffered audit events to the database in a single transaction."""
        with self._lock:
            if not self._buffer:
                return 0
            batch = self._buffer.copy()
            self._buffer.clear()

        try:
            with self.db.session() as session:
                session.add_all(
                    [
                        AuditLog(
                            user_id=ev.user_id,
                            study_id=ev.study_id,
                            mask_id=ev.mask_id,
                            action=ev.action,
                            details_json=ev.details,
                            created_at=ev.created_at,
                        )
                        for ev in batch
                    ]
                )
            logger.debug("Flushed %d buffered audit events to database", len(batch))
            return len(batch)
        except Exception:
            # Re-queue events on transient network failure so no audit history is lost
            with self._lock:
                self._buffer = batch + self._buffer
            logger.exception("Failed to flush %d audit events; re-queued for retry", len(batch))
            raise
