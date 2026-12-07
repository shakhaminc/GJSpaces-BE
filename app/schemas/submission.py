import uuid
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class DuplicateActionEnum(str, Enum):
    CHECK = "check"
    OVERRIDE = "override"
    ADD_NEW = "add_new"


class SubmissionUserSummary(BaseModel):
    id: uuid.UUID
    first_name: str
    last_name: Optional[str] = None
    email: str

    model_config = ConfigDict(from_attributes=True)


# ----------------------------------------------------
# Request Schemas
# ----------------------------------------------------

class SubmissionCreateRequest(BaseModel):
    form_id: uuid.UUID = Field(..., description="Target form UUID")
    raw_lead_id: Optional[uuid.UUID] = Field(
        None,
        description="Optional RawLead UUID when converting a raw lead after initial call",
    )
    values: Dict[str, Any] = Field(
        ...,
        description="Map of field_id (UUID string) to submitted answer value",
        example={"<field_uuid>": "Amit Sharma"},
    )
    duplicate_action: DuplicateActionEnum = Field(
        DuplicateActionEnum.CHECK,
        description="How to handle duplicate phone numbers: 'check' (warn & ask), 'override' (update existing), or 'add_new' (create new record anyway)",
    )
    override_submission_id: Optional[uuid.UUID] = Field(
        None,
        description="Specific existing submission UUID to override when duplicate_action='override' and multiple matches exist",
    )


class SubmissionUpdateRequest(BaseModel):
    values: Dict[str, Any] = Field(
        ...,
        description="Map of field_id (UUID string) to updated answer value",
    )


# ----------------------------------------------------
# Duplicate Check Schemas
# ----------------------------------------------------

class DuplicateMatchSummary(BaseModel):
    submission_id: uuid.UUID
    form_id: uuid.UUID
    form_title: str
    primary_name: Optional[str] = None
    primary_contact: Optional[str] = None
    submitted_by_name: str
    assigned_to_name: Optional[str] = None
    can_override: bool
    created_at: datetime
    updated_at: datetime


class DuplicateCheckResponse(BaseModel):
    is_duplicate: bool
    normalized_phone: str
    message: str
    prompt_options: List[str] = ["override", "add_new"]
    matches: List[DuplicateMatchSummary] = []


# ----------------------------------------------------
# Submission Response Schemas
# ----------------------------------------------------

class SubmissionValueResponse(BaseModel):
    id: uuid.UUID
    field_id: uuid.UUID
    field_name: str
    field_type: str
    value: Any
    value_text: Optional[str] = None
    display_order: int = 0


class SubmissionSummaryResponse(BaseModel):
    id: uuid.UUID
    form_id: uuid.UUID
    form_title: str
    form_type: Optional[str] = None
    primary_name: Optional[str] = None
    primary_contact: Optional[str] = None
    submitted_by: SubmissionUserSummary
    assigned_to: Optional[SubmissionUserSummary] = None
    created_at: datetime
    updated_at: datetime


class SubmissionDetailResponse(SubmissionSummaryResponse):
    action_taken: Optional[str] = None
    values: List[SubmissionValueResponse] = []


class SubmissionListResponse(BaseModel):
    items: List[SubmissionSummaryResponse]
    total: int
    page: int
    limit: int
    total_pages: int
