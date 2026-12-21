"""Authentication and login/logout session tracking with UTC timestamps."""

from __future__ import annotations

import logging
import socket

import bcrypt
from sqlalchemy import select

from mri_visualizer import __version__
from mri_visualizer.data.database import Database
from mri_visualizer.data.models import (
    AuditAction,
    AuditLog,
    User,
    UserRole,
    UserSession,
    utc_now,
)

logger = logging.getLogger(__name__)


def hash_password(plain_password: str) -> str:
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(plain_password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    return bcrypt.checkpw(plain_password.encode("utf-8"), password_hash.encode("utf-8"))


class AuthService:
    """Handles user creation, login authentication, and session timestamp logging."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def create_user(
        self,
        username: str,
        full_name: str,
        password: str,
        role: UserRole,
    ) -> User:
        with self.db.session() as session:
            user = User(
                username=username,
                full_name=full_name,
                password_hash=hash_password(password),
                role=role,
            )
            session.add(user)
            session.flush()
            logger.info("Created user username=%s role=%s", username, role.value)
            return user

    def login(self, username: str, password: str) -> tuple[User, UserSession] | None:
        """Authenticate a user, update last_login_at, open a UserSession, and log to AuditLog."""
        hostname = socket.gethostname()
        now = utc_now()

        with self.db.session() as session:
            user = session.scalar(select(User).where(User.username == username))
            if user is None or not user.is_active or not verify_password(password, user.password_hash):
                session.add(
                    AuditLog(
                        user_id=user.id if user else None,
                        action=AuditAction.LOGIN_FAILED,
                        details_json={"username": username, "hostname": hostname},
                        created_at=now,
                    )
                )
                logger.warning("Failed login attempt for username=%s from host=%s", username, hostname)
                return None

            user.last_login_at = now
            user_session = UserSession(
                user_id=user.id,
                hostname=hostname,
                app_version=__version__,
                logged_in_at=now,
            )
            session.add(user_session)
            session.flush()

            session.add(
                AuditLog(
                    user_id=user.id,
                    action=AuditAction.LOGIN,
                    details_json={
                        "session_id": user_session.id,
                        "hostname": hostname,
                        "role": user.role.value,
                    },
                    created_at=now,
                )
            )
            logger.info(
                "User logged in username=%s role=%s session_id=%s at=%s",
                user.username,
                user.role.value,
                user_session.id,
                now.isoformat(),
            )
            return user, user_session

    def logout(self, user_session_id: str) -> None:
        """Record logout timestamp on the active UserSession and write LOGOUT audit log."""
        now = utc_now()
        with self.db.session() as session:
            user_session = session.get(UserSession, user_session_id)
            if user_session is None:
                return
            user_session.logged_out_at = now
            session.add(
                AuditLog(
                    user_id=user_session.user_id,
                    action=AuditAction.LOGOUT,
                    details_json={"session_id": user_session.id},
                    created_at=now,
                )
            )
            logger.info("User session closed session_id=%s at=%s", user_session_id, now.isoformat())
