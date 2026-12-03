import uuid
from typing import Any, List, Optional
from sqlalchemy import Boolean, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin


class FormType(Base, TimestampMixin, SoftDeleteMixin):
    """Master table of form types (seeded with core enums; extensible by Super Admin)."""
    __tablename__ = "form_types"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    form_type: Mapped[str] = mapped_column(
        String(80),
        unique=True,
        nullable=False,
        index=True,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False,
    )

    forms: Mapped[List["Form"]] = relationship("Form", back_populates="form_type_obj")


class Form(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    """Represents a configurable form definition (e.g. Lead Format, Project Form)."""
    __tablename__ = "forms"

    form_type_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("form_types.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    form_title: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
        index=True
    )
    description: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False
    )

    form_type_obj: Mapped[Optional["FormType"]] = relationship(
        "FormType",
        back_populates="forms",
        lazy="selectin",
    )

    # Relationship to fields
    fields: Mapped[List["FormField"]] = relationship(
        "FormField",
        back_populates="form",
        cascade="all, delete-orphan",
        order_by="FormField.display_order",
        lazy="selectin"
    )

    @property
    def form_type(self) -> Optional[str]:
        return self.form_type_obj.form_type if self.form_type_obj else None


class FormField(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    """Individual configurable field within a form."""
    __tablename__ = "form_fields"

    form_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("forms.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    field_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )
    field_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False
    )  # text, textarea, number, select, multiselect, radio, date, boolean, phone, email
    is_required: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        nullable=False
    )
    display_order: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False
    )
    options: Mapped[Optional[Any]] = mapped_column(
        JSONB,
        nullable=True
    )  # list of strings e.g. ["1 BHK", "2 BHK"] or [{"label": ..., "value": ...}]
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False
    )

    # Relationship to form
    form: Mapped["Form"] = relationship(
        "Form",
        back_populates="fields"
    )

