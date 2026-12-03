from typing import Optional
from sqlalchemy import Boolean, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin


class ConsultationEnquiry(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    """Stores public real estate consultation enquiry submissions."""
    __tablename__ = "consultation_enquiries"

    full_name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    phone: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    service: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    location: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    budget: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    agree_privacy: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="new", index=True)


class LoanEnquiry(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    """Stores public loan enquiry submissions."""
    __tablename__ = "loan_enquiries"

    full_name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    mobile_number: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    city: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    loan_requirement: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    loan_amount: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    employment_type: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    agree_consent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="new", index=True)
