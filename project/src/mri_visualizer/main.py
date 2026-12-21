"""Main entry point for the 4D Brain Tumor MRI Visualizer."""

from __future__ import annotations

import logging
import sys

import napari
from qtpy.QtCore import QTimer
from qtpy.QtWidgets import QApplication, QDialog

from mri_visualizer.config import load_settings
from mri_visualizer.data.audit import AuditTrailService
from mri_visualizer.data.auth import AuthService
from mri_visualizer.data.database import Database
from mri_visualizer.data.models import User, UserRole
from mri_visualizer.logging_config import configure_logging
from mri_visualizer.recovery.autosave import RecoveryManager
from mri_visualizer.ui.login_dialog import LoginDialog
from mri_visualizer.ui.study_loader_widget import StudyLoaderWidget

logger = logging.getLogger(__name__)


def _seed_default_admin_if_empty(db: Database, auth: AuthService) -> None:
    """Create a default local dev account when running against a fresh database."""
    with db.session() as session:
        if session.query(User).count() == 0:
            auth.create_user(
                username="admin",
                full_name="System Administrator",
                password="admin",
                role=UserRole.SYSTEM_ADMIN,
            )
            logger.info("Seeded default dev account (username=admin, password=admin)")


def main() -> int:
    settings = load_settings()
    configure_logging(settings.logs_dir, settings.log_level)

    db = Database(settings.database_url)
    db.create_tables()

    auth_service = AuthService(db)
    audit_service = AuditTrailService(db)
    recovery_manager = RecoveryManager(settings.recovery_dir)

    _seed_default_admin_if_empty(db, auth_service)

    app = QApplication.instance() or QApplication(sys.argv)

    login_dialog = LoginDialog(auth_service)
    if login_dialog.exec() != QDialog.Accepted:
        logger.info("User cancelled login; exiting.")
        return 0

    user = login_dialog.authenticated_user
    user_session = login_dialog.active_session
    assert user is not None and user_session is not None

    pending_checkpoints = recovery_manager.list_checkpoints(user_id=user.id)
    if pending_checkpoints:
        logger.info("Found %d crash-recovery checkpoint(s) for user=%s", len(pending_checkpoints), user.username)

    viewer = napari.Viewer(
        title=f"4D MRI Brain Tumor Visualizer — {user.full_name} ({user.role.value})"
    )

    loader_widget = StudyLoaderWidget(
        viewer=viewer,
        db=db,
        audit_service=audit_service,
        current_user=user,
    )
    viewer.window.add_dock_widget(loader_widget, name="Study Ingestion (UC1)", area="right")

    # Periodic timer to flush buffered voxel-edit audit logs (keeps 60 FPS UI responsive)
    audit_timer = QTimer()
    audit_timer.setInterval(settings.audit_flush_interval_seconds * 1000)
    audit_timer.timeout.connect(audit_service.flush)
    audit_timer.start()

    def _on_app_quit() -> None:
        audit_timer.stop()
        try:
            audit_service.flush()
        except Exception:
            logger.exception("Failed to flush remaining audit logs on exit")
        auth_service.logout(user_session.id)
        logger.info("Application shut down cleanly.")

    app.aboutToQuit.connect(_on_app_quit)
    napari.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
