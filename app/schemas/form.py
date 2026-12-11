import re
import uuid
from datetime import datetime
from enum import Enum
from typing import Any, List, Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class FieldTypeEnum(str, Enum):
    TEXT = "text"
    TEXTAREA = "textarea"
    NUMBER = "number"
    SELECT = "select"
    MULTISELECT = "multiselect"
    RADIO = "radio"
    DATE = "date"
    BOOLEAN = "boolean"
    PHONE = "phone"
    EMAIL = "email"
    CHECKBOX = "checkbox"


CHOICE_FIELD_TYPES = {
    FieldTypeEnum.SELECT.value,
    FieldTypeEnum.MULTISELECT.value,
    FieldTypeEnum.RADIO.value,
}
FORM_TITLE_REGEX = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\s\-_&/().,':]{0,199}$")
FIELD_NAME_REGEX = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\s\-_&/().,'?:+]{0,254}$")


def _validate_form_title_str(value: Any) -> str:
    if not isinstance(value, str):
        raise ValueError("Form title is required. Please enter a valid form title.")
    cleaned = re.sub(r"\s+", " ", value).strip()
    if not cleaned:
        raise ValueError("Form title is required. Please enter a valid form title.")
    if len(cleaned) > 200:
        raise ValueError("Form title must not exceed 200 characters.")
    if not FORM_TITLE_REGEX.fullmatch(cleaned) or not re.search(r"[A-Za-z]", cleaned):
        raise ValueError("Please enter a valid form title.")
    return cleaned


def _validate_optional_description(value: Any) -> Optional[str]:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("Description must be a valid text string.")
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Description cannot be empty if provided. Omit it or pass null.")
    return cleaned


def _validate_strict_bool(value: Any, label: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{label} must be a boolean value (true or false).")
    return value


def _validate_field_name_str(value: Any) -> str:
    if not isinstance(value, str):
        raise ValueError("Field name is required. Please enter a valid field name.")
    cleaned = re.sub(r"\s+", " ", value).strip()
    if not cleaned:
        raise ValueError("Field name is required. Please enter a valid field name.")
    if len(cleaned) > 255:
        raise ValueError("Field name must not exceed 255 characters.")
    if not FIELD_NAME_REGEX.fullmatch(cleaned) or not re.search(r"[A-Za-z]", cleaned):
        raise ValueError("Please enter a valid field name.")
    return cleaned


def _validate_display_order_int(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("Display order must be a non-negative integer.")
    if value < 0:
        raise ValueError("Display order must be 0 or a positive integer.")
    return value


def _clean_options_list(options: Optional[List[Any]]) -> Optional[List[Any]]:
    if options is None:
        return None
    if not isinstance(options, list):
        raise ValueError("Options must be a list of values.")
    cleaned: List[Any] = []
    for item in options:
        if isinstance(item, str):
            trimmed = item.strip()
            if trimmed:
                cleaned.append(trimmed)
        elif item is not None:
            cleaned.append(item)
    return cleaned


def _validate_choice_options(field_type: Optional[str], options: Optional[List[Any]]) -> None:
    if field_type in CHOICE_FIELD_TYPES:
        if not options or len(options) == 0:
            raise ValueError(
                f"At least one non-empty option is required when field_type is '{field_type}'."
            )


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
    field_type: FieldTypeEnum = Field(..., example="text", description="Allowed field types: text, textarea, number, select, multiselect, radio, date, boolean, phone, email, checkbox")

    @field_validator("field_name", mode="before")
    @classmethod
    def validate_field_name(cls, v: Any) -> str:
        return _validate_field_name_str(v)

    @field_validator("field_type", mode="before")
    @classmethod
    def normalize_field_type(cls, v: Any) -> Any:
        if isinstance(v, str):
            return v.strip().lower()
        return v

    @field_validator("is_required", mode="before")
    @classmethod
    def validate_is_required(cls, v: Any) -> bool:
        return _validate_strict_bool(v, "is_required")

    @field_validator("is_active", mode="before")
    @classmethod
    def validate_is_active(cls, v: Any) -> bool:
        return _validate_strict_bool(v, "is_active")

    @field_validator("display_order", mode="before")
    @classmethod
    def validate_display_order(cls, v: Any) -> int:
        return _validate_display_order_int(v)

    @field_validator("options", mode="after")
    @classmethod
    def clean_options(cls, v: Optional[List[Any]]) -> Optional[List[Any]]:
        return _clean_options_list(v)

    @model_validator(mode="after")
    def validate_options_for_choice_types(self):
        ftype = self.field_type.value if isinstance(self.field_type, Enum) else self.field_type
        _validate_choice_options(ftype, self.options)
        return self


class FormFieldUpdate(BaseModel):
    field_name: Optional[str] = Field(None, example="Updated Field Name")
    field_type: Optional[FieldTypeEnum] = Field(None, example="select")
    is_required: Optional[bool] = Field(None)
    display_order: Optional[int] = Field(None)
    options: Optional[List[Any]] = Field(None)
    is_active: Optional[bool] = Field(None)

    @field_validator("field_name", mode="before")
    @classmethod
    def validate_field_name(cls, v: Any) -> Optional[str]:
        if v is None:
            return None
        return _validate_field_name_str(v)

    @field_validator("field_type", mode="before")
    @classmethod
    def normalize_field_type(cls, v: Any) -> Any:
        if v is None:
            return None
        if isinstance(v, str):
            return v.strip().lower()
        return v

    @field_validator("is_required", mode="before")
    @classmethod
    def validate_is_required(cls, v: Any) -> Optional[bool]:
        if v is None:
            return None
        return _validate_strict_bool(v, "is_required")

    @field_validator("is_active", mode="before")
    @classmethod
    def validate_is_active(cls, v: Any) -> Optional[bool]:
        if v is None:
            return None
        return _validate_strict_bool(v, "is_active")

    @field_validator("display_order", mode="before")
    @classmethod
    def validate_display_order(cls, v: Any) -> Optional[int]:
        if v is None:
            return None
        return _validate_display_order_int(v)

    @field_validator("options", mode="after")
    @classmethod
    def clean_options(cls, v: Optional[List[Any]]) -> Optional[List[Any]]:
        return _clean_options_list(v)

    @model_validator(mode="after")
    def validate_explicit_nulls_and_options(self):
        if "field_name" in self.model_fields_set and self.field_name is None:
            raise ValueError("Field name is required. Please enter a valid field name.")
        if "field_type" in self.model_fields_set and self.field_type is None:
            raise ValueError("field_type cannot be null when provided.")
        if "is_required" in self.model_fields_set and self.is_required is None:
            raise ValueError("is_required must be a boolean value (true or false).")
        if "display_order" in self.model_fields_set and self.display_order is None:
            raise ValueError("display_order must be a non-negative integer.")
        if "is_active" in self.model_fields_set and self.is_active is None:
            raise ValueError("is_active must be a boolean value (true or false).")
        if self.field_type is not None and "options" in self.model_fields_set:
            ftype = self.field_type.value if isinstance(self.field_type, Enum) else self.field_type
            _validate_choice_options(ftype, self.options)
        return self


class FormFieldResponse(FormFieldBase):
    id: uuid.UUID
    form_id: uuid.UUID
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class FormFieldReorderItem(BaseModel):
    field_id: uuid.UUID
    display_order: int

    @field_validator("display_order", mode="before")
    @classmethod
    def validate_display_order(cls, v: Any) -> int:
        return _validate_display_order_int(v)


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

    @field_validator("form_title", mode="before")
    @classmethod
    def validate_form_title(cls, v: Any) -> str:
        return _validate_form_title_str(v)

    @field_validator("description", mode="before")
    @classmethod
    def validate_description(cls, v: Any) -> Optional[str]:
        return _validate_optional_description(v)

    @field_validator("is_active", mode="before")
    @classmethod
    def validate_is_active(cls, v: Any) -> bool:
        return _validate_strict_bool(v, "is_active")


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

    @field_validator("form_title", mode="before")
    @classmethod
    def validate_form_title(cls, v: Any) -> Optional[str]:
        if v is None:
            return None
        return _validate_form_title_str(v)

    @field_validator("description", mode="before")
    @classmethod
    def validate_description(cls, v: Any) -> Optional[str]:
        return _validate_optional_description(v)

    @field_validator("is_active", mode="before")
    @classmethod
    def validate_is_active(cls, v: Any) -> Optional[bool]:
        if v is None:
            return None
        return _validate_strict_bool(v, "is_active")

    @model_validator(mode="after")
    def validate_explicit_nulls(self):
        if "form_title" in self.model_fields_set and self.form_title is None:
            raise ValueError("Form title is required. Please enter a valid form title.")
        if "is_active" in self.model_fields_set and self.is_active is None:
            raise ValueError("is_active must be a boolean value (true or false).")
        return self


class FormResponse(FormBase):
    id: uuid.UUID
    form_type: Optional[str] = None
    field_count: int = 0
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class FormDetailResponse(FormResponse):
    fields: List[FormFieldResponse] = []
