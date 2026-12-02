import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any, List, Optional
from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.submission import FormSubmission
    from app.models.user import User


class RawLeadBatch(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Tracks each CSV upload batch and its assignment review/confirmation lifecycle."""
    __tablename__ = "raw_lead_batches"

    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    source_label: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    uploaded_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    assignment_status: Mapped[str] = mapped_column(
        String(30),
        default="pending_review",
        nullable=False,
        index=True,
    )  # pending_review | confirmed
    confirmed_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    confirmed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    total_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    imported_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duplicate_skipped_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    uploader: Mapped["User"] = relationship("User", foreign_keys=[uploaded_by], lazy="selectin")
    confirmer: Mapped[Optional["User"]] = relationship("User", foreign_keys=[confirmed_by], lazy="selectin")
    leads: Mapped[List["RawLead"]] = relationship(
        "RawLead",
        back_populates="batch",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class RawLead(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    """Represents a raw lead imported from CSV and optionally assigned to an employee."""
    __tablename__ = "raw_leads"

    batch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("raw_lead_batches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    mobile_no: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    normalized_mobile: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    extra_data: Mapped[Optional[Any]] = mapped_column(JSONB, nullable=True)

    status: Mapped[str] = mapped_column(
        String(50),
        default="new",
        nullable=False,
        index=True,
    )  # new, called, interested, not_interested, no_answer, converted
    remarks: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    assigned_to: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    assigned_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    assigned_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    converted_submission_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("form_submissions.id", ondelete="SET NULL"),
        nullable=True,
    )

    batch: Mapped["RawLeadBatch"] = relationship("RawLeadBatch", back_populates="leads", lazy="selectin")
    assignee: Mapped[Optional["User"]] = relationship("User", foreign_keys=[assigned_to], lazy="selectin")
    assigner: Mapped[Optional["User"]] = relationship("User", foreign_keys=[assigned_by], lazy="selectin")
    converted_submission: Mapped[Optional["FormSubmission"]] = relationship("FormSubmission", lazy="selectin")
