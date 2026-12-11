import uuid
from typing import TYPE_CHECKING, Any, List, Optional
from sqlalchemy import ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.form import Form, FormField
    from app.models.user import User


class FormSubmission(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    """Master record created when an employee or admin submits a configurable form."""
    __tablename__ = "form_submissions"

    form_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forms.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    submitted_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    assigned_to: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # Auto-extracted summary columns for fast list views, search, and duplicate phone detection
    primary_name: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        index=True,
    )
    primary_contact: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,
        index=True,
    )
    normalized_contact: Mapped[Optional[str]] = mapped_column(
        String(30),
        nullable=True,
        index=True,
    )

    # Relationships
    form: Mapped["Form"] = relationship("Form", lazy="selectin")
    submitter: Mapped["User"] = relationship("User", foreign_keys=[submitted_by], lazy="selectin")
    assignee: Mapped[Optional["User"]] = relationship("User", foreign_keys=[assigned_to], lazy="selectin")
    values: Mapped[List["FormSubmissionValue"]] = relationship(
        "FormSubmissionValue",
        back_populates="submission",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class FormSubmissionValue(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Stores an individual field answer for a form submission with field metadata snapshot."""
    __tablename__ = "form_submission_values"
    __table_args__ = (
        UniqueConstraint("submission_id", "field_id", name="uq_submission_field"),
    )

    submission_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("form_submissions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    field_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("form_fields.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    field_name_snapshot: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    field_type_snapshot: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )
    value_json: Mapped[Optional[Any]] = mapped_column(
        JSONB,
        nullable=True,
    )
    value_text: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )

    submission: Mapped["FormSubmission"] = relationship("FormSubmission", back_populates="values")
    field: Mapped["FormField"] = relationship("FormField", lazy="selectin")
