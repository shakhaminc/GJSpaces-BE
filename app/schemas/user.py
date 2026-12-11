import re
import uuid
from datetime import datetime
from enum import Enum
from typing import Optional
from pydantic import BaseModel, EmailStr, Field, field_validator


NAME_REGEX = re.compile(r"^[A-Za-z][A-Za-z\s.'-]*$")
STRICT_EMAIL_REGEX = re.compile(r"^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}$")
PHONE_10_DIGITS_REGEX = re.compile(r"^\d{10}$")


class RoleNameEnum(str, Enum):
    SUPER_ADMIN = "Super Admin"
    MANAGER = "Manager"
    EMPLOYEE = "Employee"


class RoleResponse(BaseModel):
    id: int
    role_name: str

    class Config:
        from_attributes = True


class UserCreate(BaseModel):
    first_name: str = Field(..., min_length=1, max_length=100, example="Rajesh")
    last_name: Optional[str] = Field(None, max_length=100, example="Kumar")
    email: EmailStr = Field(..., example="rajesh@gjspaces.com")
    contact_number: str = Field(..., example="9876543210")
    password: str = Field(..., min_length=6, example="SecurePassword123!")
    role_id: Optional[int] = Field(None, description="Role ID (2 for Manager, 3 for Employee). Defaults to 3 (Employee) if omitted.")
    role_name: Optional[str] = Field(None, description="Alternatively pass role name: 'Manager' or 'Employee'")
    status: str = Field("active", example="active")

    @field_validator("first_name", mode="before")
    @classmethod
    def validate_first_name(cls, v: str) -> str:
        if not isinstance(v, str):
            raise ValueError("First name must be a valid string.")
        cleaned = re.sub(r"\s+", " ", v).strip()
        if not cleaned or not NAME_REGEX.fullmatch(cleaned):
            raise ValueError(
                "First name must start with a letter and contain only letters, spaces, dots, apostrophes, or hyphens."
            )
        return cleaned

    @field_validator("last_name", mode="before")
    @classmethod
    def validate_last_name(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        if not isinstance(v, str):
            raise ValueError("Last name must be a valid string.")
        cleaned = re.sub(r"\s+", " ", v).strip()
        if not cleaned:
            return None
        if not NAME_REGEX.fullmatch(cleaned):
            raise ValueError(
                "Last name must start with a letter and contain only letters, spaces, dots, apostrophes, or hyphens."
            )
        return cleaned

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        if not isinstance(v, str):
            raise ValueError("Email must be a valid string.")
        return v.strip().lower()

    @field_validator("email", mode="after")
    @classmethod
    def validate_strict_email(cls, v: EmailStr) -> EmailStr:
        email_str = str(v).strip().lower()
        if not STRICT_EMAIL_REGEX.fullmatch(email_str):
            raise ValueError("Please provide a valid email address with a valid domain (e.g. user@example.com).")
        return email_str

    @field_validator("contact_number", mode="before")
    @classmethod
    def validate_contact_number(cls, v: str) -> str:
        if not isinstance(v, str):
            raise ValueError("Contact number must be a 10-digit numeric string.")
        cleaned = v.strip()
        if not PHONE_10_DIGITS_REGEX.fullmatch(cleaned):
            raise ValueError("Contact number must be strictly 10 digits (numbers only, no letters or country prefix).")
        return cleaned

    @field_validator("status", mode="before")
    @classmethod
    def validate_status(cls, v: str) -> str:
        cleaned = str(v).strip().lower() if v is not None else "active"
        if cleaned not in ("active", "inactive"):
            raise ValueError("Status must be either 'active' or 'inactive'.")
        return cleaned


class UserMeResponse(BaseModel):
    role_name: str
    first_name: str
    last_name: Optional[str] = None
    email: EmailStr
    contact_number: str

    class Config:
        from_attributes = True


class UserResponse(BaseModel):
    id: uuid.UUID
    first_name: str
    last_name: Optional[str] = None
    email: EmailStr
    contact_number: str
    role_name: str
    status: str

    class Config:
        from_attributes = True


class UserDeleteResponse(BaseModel):
    message: str
    user_id: uuid.UUID

