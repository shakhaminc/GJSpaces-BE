import uuid
from typing import Optional
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.schemas.user import UserResponse


class LoginRequest(BaseModel):
    email: str = Field(..., example="admin@gjspaces.com", description="User email or contact number")
    password: str = Field(..., example="password1234")


class LoginInitiateResponse(BaseModel):
    message: str = "OTP has been sent to your registered email address."
    email: str
    otp_sent: bool = True


class VerifyOTPRequest(BaseModel):
    email: str = Field(..., example="admin@gjspaces.com", description="User email or contact number")
    otp: str = Field(..., min_length=6, max_length=6, example="123456", description="6-digit verification code")


class ResendOTPRequest(BaseModel):
    email: str = Field(..., example="admin@gjspaces.com", description="User email or contact number")


class TokenResponse(BaseModel):
    message: str = Field("Authentication successful.", example="Authentication successful.")
    access_token: str
    token_type: str = "bearer"
    role_name: Optional[str] = None
    email: Optional[str] = None


class CurrentUser(BaseModel):
    id: uuid.UUID
    email: str
    role_name: str
    status: str


class ForgotPasswordRequest(BaseModel):
    email: EmailStr = Field(..., example="employee@gjspaces.com", description="Registered user email address")

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        if isinstance(v, str):
            return v.strip().lower()
        return v


class ForgotPasswordResponse(BaseModel):
    message: str
    email: str
    reset_link_sent: bool = True


class ResetTokenValidateResponse(BaseModel):
    valid: bool = True
    email: str
    message: str = "Password reset token is valid."


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=16, description="Password reset token received via email")
    new_password: str = Field(..., min_length=6, max_length=128, description="New password (minimum 6 characters)")
    confirm_password: Optional[str] = Field(None, description="Optional password confirmation")

    @field_validator("token", mode="before")
    @classmethod
    def clean_token(cls, v: str) -> str:
        if not isinstance(v, str) or not v.strip():
            raise ValueError("Reset token is required.")
        return v.strip()

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("New password cannot be blank or whitespace only.")
        return v

    @model_validator(mode="after")
    def verify_passwords_match(self):
        if self.confirm_password is not None and self.confirm_password != self.new_password:
            raise ValueError("new_password and confirm_password do not match.")
        return self


class ResetPasswordResponse(BaseModel):
    message: str
    email: str

