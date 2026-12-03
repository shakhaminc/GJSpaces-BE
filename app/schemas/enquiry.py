import re
import uuid
from datetime import datetime
from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

SUPPORTED_CONSULTATION_SERVICES = [
    "Residential Properties",
    "Commercial Properties",
    "Plots & Land",
    "Senior Living",
    "Studio Apartments",
    "Loan & Mortgage Solutions",
    "TDS Consultation",
    "Capital Gains Consultation",
    "Off-Market Land & Joint Venture",
    "General Asset Advisory",
]

SUPPORTED_CONSULTATION_BUDGETS = [
    "₹50 Lakhs - ₹1.5 Crore",
    "₹1.5 Crore - ₹5 Crore",
    "₹5 Crore - ₹15 Crore",
    "₹15 Crore+ (Institutional)",
    "Undetermined / Under Advisory",
]

SUPPORTED_LOAN_REQUIREMENTS = [
    "Home Loan",
    "Loan Against Property (LAP)",
    "Business Loan",
    "Working Capital Loan (CC/OD)",
    "Personal Loan",
    "Car Loan",
    "Balance Transfer / Top-up Loan",
    "Other",
]

SUPPORTED_LOAN_AMOUNTS = [
    "Below ₹10 Lakhs",
    "₹10–25 Lakhs",
    "₹25–50 Lakhs",
    "₹50 Lakhs–1 Crore",
    "₹1–5 Crores",
    "Above ₹5 Crores",
]

SUPPORTED_EMPLOYMENT_TYPES = [
    "Salaried",
    "Self-Employed Professional",
    "Proprietor",
    "Partnership Firm",
    "LLP",
    "Private Limited Company",
    "Other",
]

PHONE_ALLOWED_CHARS_RE = re.compile(r"^[+\d\s\-()]+$")
TEN_DIGITS_RE = re.compile(r"^\d{10}$")


def _clean_optional_str(v: Optional[str]) -> Optional[str]:
    if v is None:
        return None
    cleaned = str(v).strip()
    return cleaned if cleaned else None


def _match_supported(value: str, allowed: List[str], field_label: str) -> str:
    cleaned = value.strip()
    # Normalize dash variants so both '-' and '–' match seamlessly
    norm_input = cleaned.replace("-", "–").lower()
    for item in allowed:
        if item.replace("-", "–").lower() == norm_input:
            return item
    raise ValueError(f"Invalid {field_label}. Supported values: {allowed}")


class EnquiryStatusEnum(str, Enum):
    NEW = "new"
    CONTACTED = "contacted"
    IN_PROGRESS = "in_progress"
    CLOSED = "closed"


# ----------------------------------------------------
# Public Submission Request Schemas
# ----------------------------------------------------

class ConsultationEnquiryCreate(BaseModel):
    fullName: str = Field(..., example="Aarav Mehta")
    phone: str = Field(..., example="+91 9876543210")
    service: str = Field(..., example="Residential Properties")
    email: Optional[EmailStr] = Field(None, example="aarav@example.com")
    location: Optional[str] = Field(None, example="Baner, Pune")
    budget: Optional[str] = Field(None, example="₹1.5 Crore - ₹5 Crore")
    description: Optional[str] = Field(None, example="Looking for a 3 BHK residence near Baner Highway.")
    agreePrivacy: bool = Field(..., example=True)

    @field_validator("fullName")
    @classmethod
    def validate_full_name(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 2:
            raise ValueError("fullName must be at least 2 characters long.")
        return cleaned

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned or not PHONE_ALLOWED_CHARS_RE.match(cleaned):
            raise ValueError("phone may only contain digits, +, spaces, hyphens, and brackets.")
        digits = "".join(ch for ch in cleaned if ch.isdigit())
        if len(digits) < 8 or len(digits) > 15:
            raise ValueError("phone must contain between 8 and 15 digits.")
        return cleaned

    @field_validator("service")
    @classmethod
    def validate_service(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("service must be a non-empty string.")
        return cleaned

    @field_validator("email", mode="before")
    @classmethod
    def empty_email_to_none(cls, v):
        return _clean_optional_str(v)

    @field_validator("location", "budget", "description", mode="before")
    @classmethod
    def clean_optional_fields(cls, v):
        return _clean_optional_str(v)

    @field_validator("agreePrivacy")
    @classmethod
    def validate_agree_privacy(cls, v: bool) -> bool:
        if v is not True:
            raise ValueError("agreePrivacy must be true.")
        return v


class LoanEnquiryCreate(BaseModel):
    fullName: str = Field(..., example="Priya Kulkarni")
    mobileNumber: str = Field(..., example="9876543210")
    email: Optional[EmailStr] = Field(None, example="priya@example.com")
    city: str = Field(..., example="Pune")
    loanRequirement: str = Field(..., example="Home Loan")
    loanAmount: str = Field(..., example="₹50 Lakhs–1 Crore")
    employmentType: str = Field(..., example="Salaried")
    agreeConsent: bool = Field(..., example=True)

    @field_validator("fullName")
    @classmethod
    def validate_full_name(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 2:
            raise ValueError("fullName must be at least 2 characters long.")
        return cleaned

    @field_validator("mobileNumber")
    @classmethod
    def validate_mobile_number(cls, v: str) -> str:
        cleaned = v.strip()
        if not TEN_DIGITS_RE.match(cleaned):
            raise ValueError("mobileNumber must be exactly 10 numeric digits.")
        return cleaned

    @field_validator("email", mode="before")
    @classmethod
    def empty_email_to_none(cls, v):
        return _clean_optional_str(v)

    @field_validator("city")
    @classmethod
    def validate_city(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("city must be a non-empty string.")
        return cleaned

    @field_validator("loanRequirement")
    @classmethod
    def validate_loan_requirement(cls, v: str) -> str:
        return _match_supported(v, SUPPORTED_LOAN_REQUIREMENTS, "loanRequirement")

    @field_validator("loanAmount")
    @classmethod
    def validate_loan_amount(cls, v: str) -> str:
        return _match_supported(v, SUPPORTED_LOAN_AMOUNTS, "loanAmount")

    @field_validator("employmentType")
    @classmethod
    def validate_employment_type(cls, v: str) -> str:
        return _match_supported(v, SUPPORTED_EMPLOYMENT_TYPES, "employmentType")

    @field_validator("agreeConsent")
    @classmethod
    def validate_agree_consent(cls, v: bool) -> bool:
        if v is not True:
            raise ValueError("agreeConsent must be true.")
        return v


# ----------------------------------------------------
# Response Schemas
# ----------------------------------------------------

class NotificationStatus(BaseModel):
    adminEmailStatus: str
    clientEmailStatus: str


class EnquiryCreateResponse(BaseModel):
    success: bool = True
    enquiryId: uuid.UUID
    message: str = "Thank you for your enquiry! Our team will contact you shortly."
    notifications: NotificationStatus
    createdAt: datetime


class ConsultationEnquiryResponse(BaseModel):
    id: uuid.UUID
    fullName: str
    phone: str
    service: str
    email: Optional[str] = None
    location: Optional[str] = None
    budget: Optional[str] = None
    description: Optional[str] = None
    agreePrivacy: bool
    status: str
    createdAt: datetime
    updatedAt: datetime

    model_config = ConfigDict(from_attributes=True)


class LoanEnquiryResponse(BaseModel):
    id: uuid.UUID
    fullName: str
    mobileNumber: str
    email: Optional[str] = None
    city: str
    loanRequirement: str
    loanAmount: str
    employmentType: str
    agreeConsent: bool
    status: str
    createdAt: datetime
    updatedAt: datetime

    model_config = ConfigDict(from_attributes=True)


class ConsultationEnquiryListResponse(BaseModel):
    items: List[ConsultationEnquiryResponse]
    total: int
    page: int
    limit: int
    totalPages: int


class LoanEnquiryListResponse(BaseModel):
    items: List[LoanEnquiryResponse]
    total: int
    page: int
    limit: int
    totalPages: int


class EnquiryStatusUpdateRequest(BaseModel):
    status: EnquiryStatusEnum
