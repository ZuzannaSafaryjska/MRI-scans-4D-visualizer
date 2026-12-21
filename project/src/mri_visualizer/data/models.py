"""SQLAlchemy 2.0 ORM models for the 4D MRI Brain Tumor Visualizer."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utc_now() -> datetime:
    """Return timezone-aware current UTC timestamp."""
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    pass


class UserRole(str, enum.Enum):
    CLINICAL_ANNOTATOR = "clinical_annotator"
    REVIEWING_RADIOLOGIST = "reviewing_radiologist"
    ONCOLOGIST = "oncologist"
    RESEARCH_CONSUMER = "research_consumer"
    SYSTEM_ADMIN = "system_admin"


class MaskStatus(str, enum.Enum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    APPROVED = "approved"
    REJECTED = "rejected"


class KineticProfileType(str, enum.Enum):
    TYPE_I_PERSISTENT = "Type I (Persistent)"
    TYPE_II_PLATEAU = "Type II (Plateau)"
    TYPE_III_WASHOUT = "Type III (Wash-out)"


class AuditAction(str, enum.Enum):
    LOGIN = "LOGIN"
    LOGIN_FAILED = "LOGIN_FAILED"
    LOGOUT = "LOGOUT"
    INGEST = "INGEST"
    DEIDENTIFY = "DEIDENTIFY"
    VOXEL_EDIT = "VOXEL_EDIT"
    MASK_SUBMIT = "MASK_SUBMIT"
    SIGN_OFF = "SIGN_OFF"
    PERFUSION_ANALYSIS = "PERFUSION_ANALYSIS"
    EXPORT = "EXPORT"
    RECOVERY_RESTORE = "RECOVERY_RESTORE"


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(128), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(Enum(UserRole), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    sessions: Mapped[list[UserSession]] = relationship(back_populates="user")


class UserSession(Base):
    """Tracks every user login and logout with UTC timestamps."""

    __tablename__ = "user_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id"), index=True, nullable=False
    )
    hostname: Mapped[str] = mapped_column(String(128), nullable=False)
    app_version: Mapped[str] = mapped_column(String(32), nullable=False)
    logged_in_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    logged_out_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped[User] = relationship(back_populates="sessions")


class Study(Base):
    """Indexed metadata for an ingested 4D MRI dataset (raw voxels stay on disk)."""

    __tablename__ = "studies"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    study_uid: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    modality: Mapped[str] = mapped_column(String(32), nullable=False)  # FLAIR, T1w, T1gd, T2w
    source_format: Mapped[str] = mapped_column(String(16), nullable=False)  # dicom, nifti, nrrd
    shape_xyzt: Mapped[list[int]] = mapped_column(JSON, nullable=False)
    voxel_spacing_mm: Mapped[list[float]] = mapped_column(JSON, nullable=False)
    bit_depth: Mapped[int] = mapped_column(Integer, nullable=False)
    is_deidentified: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    ingested_by_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id"), nullable=False
    )
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    masks: Mapped[list[AnnotationMask]] = relationship(back_populates="study")


class AnnotationMask(Base):
    """Metadata and cloud storage reference for a delineated ROI/VOI mask."""

    __tablename__ = "annotation_masks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    study_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("studies.id"), index=True, nullable=False
    )
    author_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id"), index=True, nullable=False
    )
    label_name: Mapped[str] = mapped_column(String(128), nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    volume_cm3: Mapped[float | None] = mapped_column(Float, nullable=True)
    file_format: Mapped[str] = mapped_column(String(16), nullable=False)  # nifti, dicom-seg, nrrd
    storage_path: Mapped[str] = mapped_column(String(512), nullable=False)
    status: Mapped[MaskStatus] = mapped_column(
        Enum(MaskStatus), default=MaskStatus.DRAFT, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    study: Mapped[Study] = relationship(back_populates="masks")


class Adjudication(Base):
    """UC3 Quality Adjudication record comparing multi-observer masks & signing off ground truth."""

    __tablename__ = "adjudications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    study_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("studies.id"), index=True, nullable=False
    )
    mask_a_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("annotation_masks.id"), nullable=False
    )
    mask_b_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("annotation_masks.id"), nullable=False
    )
    final_mask_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("annotation_masks.id"), nullable=False
    )
    reviewer_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id"), nullable=False
    )
    dice_score: Mapped[float] = mapped_column(Float, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    signed_off_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class PerfusionResult(Base):
    """UC3 Perfusion Profiling metrics (TIC, TTP, MER, Kinetic Type) & PDF report reference."""

    __tablename__ = "perfusion_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    mask_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("annotation_masks.id"), index=True, nullable=False
    )
    tic_values_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    ttp_seconds: Mapped[float] = mapped_column(Float, nullable=False)
    mer_percent: Mapped[float] = mapped_column(Float, nullable=False)
    kinetic_type: Mapped[KineticProfileType] = mapped_column(
        Enum(KineticProfileType), nullable=False
    )
    pdf_storage_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class AuditLog(Base):
    """Immutable chronological Audit Trail for clinical traceability & login history."""

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id"), index=True, nullable=True
    )
    study_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("studies.id"), index=True, nullable=True
    )
    mask_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("annotation_masks.id"), nullable=True
    )
    action: Mapped[AuditAction] = mapped_column(Enum(AuditAction), index=True, nullable=False)
    details_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, index=True, nullable=False
    )
