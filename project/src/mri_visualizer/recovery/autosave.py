"""Local crash-recovery checkpoint manager ensuring RPO < 60 seconds (NFR1)."""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class RecoveryCheckpoint:
    study_id: str
    user_id: str
    mask_name: str
    saved_at_utc: str
    array_file: str


class RecoveryManager:
    """Saves and restores dirty Annotation Mask arrays locally."""

    def __init__(self, recovery_dir: Path) -> None:
        self.recovery_dir = recovery_dir
        self.recovery_dir.mkdir(parents=True, exist_ok=True)

    def _manifest_path(self, study_id: str, user_id: str) -> Path:
        return self.recovery_dir / f"{study_id}_{user_id}.json"

    def _array_path(self, study_id: str, user_id: str) -> Path:
        return self.recovery_dir / f"{study_id}_{user_id}.npz"

    def save_checkpoint(
        self,
        study_id: str,
        user_id: str,
        mask_name: str,
        mask_array: np.ndarray,
    ) -> RecoveryCheckpoint:
        """Atomically persist a compressed mask snapshot and JSON manifest."""
        array_path = self._array_path(study_id, user_id)
        tmp_array_path = array_path.with_suffix(".tmp.npz")
        np.savez_compressed(tmp_array_path, mask=mask_array)
        tmp_array_path.replace(array_path)

        checkpoint = RecoveryCheckpoint(
            study_id=study_id,
            user_id=user_id,
            mask_name=mask_name,
            saved_at_utc=datetime.now(timezone.utc).isoformat(),
            array_file=array_path.name,
        )
        manifest_path = self._manifest_path(study_id, user_id)
        manifest_path.write_text(json.dumps(asdict(checkpoint), indent=2), encoding="utf-8")
        logger.debug("Saved crash-recovery checkpoint for study=%s user=%s", study_id, user_id)
        return checkpoint

    def list_checkpoints(self, user_id: str | None = None) -> list[RecoveryCheckpoint]:
        """Find any unclosed recovery checkpoints on startup."""
        checkpoints: list[RecoveryCheckpoint] = []
        for manifest_path in sorted(self.recovery_dir.glob("*.json")):
            try:
                data = json.loads(manifest_path.read_text(encoding="utf-8"))
                cp = RecoveryCheckpoint(**data)
                if user_id is None or cp.user_id == user_id:
                    checkpoints.append(cp)
            except Exception:
                logger.warning("Skipping corrupt recovery manifest: %s", manifest_path)
        return checkpoints

    def load_checkpoint(self, checkpoint: RecoveryCheckpoint) -> np.ndarray:
        array_path = self.recovery_dir / checkpoint.array_file
        with np.load(array_path) as data:
            return data["mask"]

    def clear_checkpoint(self, study_id: str, user_id: str) -> None:
        """Remove local recovery files once the mask is safely persisted."""
        for path in (self._manifest_path(study_id, user_id), self._array_path(study_id, user_id)):
            if path.exists():
                path.unlink()
        logger.debug("Cleared crash-recovery checkpoint for study=%s user=%s", study_id, user_id)
