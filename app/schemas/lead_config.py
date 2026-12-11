import re
from typing import Optional
from pydantic import BaseModel, Field, field_validator

CONFIG_NAME_REGEX = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\s\-_&/()]{0,99}$")


def _validate_config_name(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("Name must be a valid string.")
    cleaned = re.sub(r"\s+", " ", value).strip()
    if not cleaned:
        raise ValueError("Name cannot be empty.")
    if not CONFIG_NAME_REGEX.fullmatch(cleaned) or not re.search(r"[A-Za-z]", cleaned):
        raise ValueError(
            "Name must contain letters and only valid characters (letters, numbers, spaces, '-', '_', '&', '/', '()')."
        )
    return cleaned


class LeadConfigItemCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100, example="Instagram", description="Unique name")
    description: Optional[str] = Field(None, max_length=255, example="Leads from Instagram ads", description="Optional description")

    @field_validator("name", mode="before")
    @classmethod
    def validate_name(cls, v: str) -> str:
        return _validate_config_name(v)


class LeadConfigItemUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100, example="Instagram Ads")
    description: Optional[str] = Field(None, max_length=255)
    is_active: Optional[bool] = Field(None, example=True)

    @field_validator("name", mode="before")
    @classmethod
    def validate_name(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return _validate_config_name(v)


class LeadConfigItemResponse(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    is_active: bool = True

    class Config:
        from_attributes = True


class LeadConfigDeleteResponse(BaseModel):
    message: str
    id: int
