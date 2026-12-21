"""Unit tests for authentication, login/logout timestamps, audit trail, and crash recovery."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from sqlalchemy import select

from mri_visualizer.data.audit import AuditTrailService
from mri_visualizer.data.auth import AuthService
from mri_visualizer.data.database import Database
from mri_visualizer.data.models import AuditAction, AuditLog, UserRole, UserSession
from mri_visualizer.recovery.autosave import RecoveryManager


def test_login_logout_timestamps_and_audit_logs() -> None:
    db = Database("sqlite:///:memory:")
    db.create_tables()
    auth = AuthService(db)

    user = auth.create_user(
        username="dr_smith",
        full_name="Dr. Jane Smith",
        password="secret-password",
        role=UserRole.CLINICAL_ANNOTATOR,
    )

    # Failed login should be logged
    assert auth.login("dr_smith", "wrong-password") is None

    # Successful login should set last_login_at and open a UserSession
    result = auth.login("dr_smith", "secret-password")
    assert result is not None
    logged_in_user, user_session = result
    assert logged_in_user.id == user.id
    assert logged_in_user.last_login_at is not None
    assert user_session.logged_in_at is not None
    assert user_session.logged_out_at is None

    # Logout should stamp logged_out_at
    auth.logout(user_session.id)

    with db.session() as session:
        closed_session = session.get(UserSession, user_session.id)
        assert closed_session is not None
        assert closed_session.logged_out_at is not None
        assert closed_session.logged_out_at >= closed_session.logged_in_at

        logs = list(session.scalars(select(AuditLog).order_by(AuditLog.id)))
        actions = [log.action for log in logs]
        assert actions == [AuditAction.LOGIN_FAILED, AuditAction.LOGIN, AuditAction.LOGOUT]
        assert all(log.created_at is not None for log in logs)


def test_batched_voxel_audit_flush() -> None:
    db = Database("sqlite:///:memory:")
    db.create_tables()
    auth = AuthService(db)
    audit = AuditTrailService(db)

    user = auth.create_user("annotator1", "Annotator One", "pass123", UserRole.CLINICAL_ANNOTATOR)
    audit.enqueue_voxel_edit(user.id, "study-1", None, {"slice_z": 12, "voxels_added": 45})
    audit.enqueue_voxel_edit(user.id, "study-1", None, {"slice_z": 13, "voxels_added": 30})

    flushed = audit.flush()
    assert flushed == 2
    assert audit.flush() == 0

    with db.session() as session:
        logs = list(session.scalars(select(AuditLog)))
        assert len(logs) == 2
        assert all(log.action == AuditAction.VOXEL_EDIT for log in logs)


def test_recovery_checkpoint_save_load_clear(tmp_path: Path) -> None:
    manager = RecoveryManager(tmp_path)
    mask = np.zeros((4, 8, 8), dtype=np.uint8)
    mask[1, 2:5, 2:5] = 1

    cp = manager.save_checkpoint("study-42", "user-7", "tumor_core", mask)
    found = manager.list_checkpoints(user_id="user-7")
    assert len(found) == 1
    assert found[0].saved_at_utc == cp.saved_at_utc

    restored = manager.load_checkpoint(found[0])
    assert np.array_equal(restored, mask)

    manager.clear_checkpoint("study-42", "user-7")
    assert manager.list_checkpoints(user_id="user-7") == []
