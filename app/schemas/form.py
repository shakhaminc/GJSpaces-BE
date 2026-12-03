import re
import uuid
from datetime import datetime
from enum import Enum
from typing import Any, List, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator


class FormTypeEnum(str, Enum):
    LEAD_FORM = "lead_form"
    LOAN_FORM = "loan_form"
    PROJECT_FORM = "project_form"
    PLOTTING_FORM = "plotting_form"
    COMMERCIAL_PROJECT_FORM = "commercial_project_form"


FORM_TYPE_KEY_RE = re.compile(r"^[a-z][a-z0-9_]*$")


def normalize_form_type_key(raw: str) -> str:
    """Normalizes a form_type string (e.g. 'Site Visit Form' -> 'site_visit_form') and validates format."""
    cleaned = re.sub(r"[\s\-]+", "_", raw.strip().lower())
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    if not cleaned or len(cleaned) > 80 or not FORM_TYPE_KEY_RE.match(cleaned):
        raise ValueError(
            "form_type must start with a letter and contain only lowercase letters, numbers, and underscores."
        )
    return cleaned


# ----------------------------------------------------
# Form Type Schemas
# ----------------------------------------------------

class FormTypeCreate(BaseModel):
    form_type: str = Field(..., example="site_visit_form", description="Unique snake_case form type key")
    is_active: bool = Field(True, description="Whether this form type is active")

    @field_validator("form_type")
    @classmethod
    def validate_form_type(cls, v: str) -> str:
        return normalize_form_type_key(v)


class FormTypeUpdate(BaseModel):
    form_type: Optional[str] = Field(None, example="updated_form_type")
    is_active: Optional[bool] = Field(None)

    @field_validator("form_type")
    @classmethod
    def validate_form_type(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return normalize_form_type_key(v)


class FormTypeResponse(BaseModel):
    id: int
    form_type: str
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ----------------------------------------------------
# Form Field Schemas
# ----------------------------------------------------

class FormFieldBase(BaseModel):
    field_name: str = Field(..., example="Customer Contact No.", description="Name or label of the field")
    field_type: str = Field(..., example="text", description="Field type: text, textarea, number, select, multiselect, radio, date, boolean, phone, email")
    is_required: bool = Field(False, description="Whether this field is mandatory")
    display_order: int = Field(0, description="Display order sequence")
    options: Optional[List[Any]] = Field(None, example=["1 BHK", "2 BHK", "3 BHK"], description="List of options for select, multiselect, or radio fields")
    is_active: bool = Field(True, description="Whether this field is active")


class FormFieldCreate(FormFieldBase):
    pass


class FormFieldUpdate(BaseModel):
    field_name: Optional[str] = Field(None, example="Updated Field Name")
    field_type: Optional[str] = Field(None, example="select")
    is_required: Optional[bool] = Field(None)
    display_order: Optional[int] = Field(None)
    options: Optional[List[Any]] = Field(None)
    is_active: Optional[bool] = Field(None)


class FormFieldResponse(FormFieldBase):
    id: uuid.UUID
    form_id: uuid.UUID
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class FormFieldReorderItem(BaseModel):
    field_id: uuid.UUID
    display_order: int


class FormFieldReorderRequest(BaseModel):
    orders: List[FormFieldReorderItem] = Field(..., description="List of field IDs and their new display_order")


# ----------------------------------------------------
# Form Schemas
# ----------------------------------------------------

class FormBase(BaseModel):
    form_title: str = Field(..., example="Lead Format", description="Title of the form")
    description: Optional[str] = Field(None, example="Form for capturing new buyer leads", description="Description or instructions for the form")
    is_active: bool = Field(True, description="Whether the form is active")


class FormCreate(FormBase):
    form_type: str = Field(..., example="lead_form", description="Form type key from /forms/types (e.g. lead_form, loan_form, project_form, plotting_form, commercial_project_form)")

    @field_validator("form_type")
    @classmethod
    def validate_form_type(cls, v: str) -> str:
        return normalize_form_type_key(v)


class FormUpdate(BaseModel):
    form_type: Optional[str] = Field(None, example="lead_form")
    form_title: Optional[str] = Field(None, example="Updated Form Title")
    description: Optional[str] = Field(None)
    is_active: Optional[bool] = Field(None)

    @field_validator("form_type")
    @classmethod
    def validate_form_type(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return normalize_form_type_key(v)


class FormResponse(FormBase):
    id: uuid.UUID
    form_type: Optional[str] = None
    field_count: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class FormDetailResponse(FormResponse):
    fields: List[FormFieldResponse] = []
