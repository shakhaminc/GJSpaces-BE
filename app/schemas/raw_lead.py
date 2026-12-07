import uuid
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class AssignmentModeEnum(str, Enum):
    UNASSIGNED = "unassigned"
    SINGLE = "single"
    ROUND_ROBIN = "round_robin"


class DuplicatePolicyEnum(str, Enum):
    SKIP = "skip"
    ALLOW = "allow"


class BatchAssignmentStatusEnum(str, Enum):
    PENDING_REVIEW = "pending_review"
    CONFIRMED = "confirmed"


class RawLeadStatusEnum(str, Enum):
    NEW = "new"
    CALLED = "called"
    INTERESTED = "interested"
    NOT_INTERESTED = "not_interested"
    NO_ANSWER = "no_answer"
    CONVERTED = "converted"


class RawLeadUserSummary(BaseModel):
    id: uuid.UUID
    first_name: str
    last_name: Optional[str] = None
    email: str

    model_config = ConfigDict(from_attributes=True)


# ----------------------------------------------------
# Import & Row Report Schemas
# ----------------------------------------------------

class RawLeadRowIssue(BaseModel):
    row_number: int
    name: Optional[str] = None
    mobile_no: Optional[str] = None
    reason: str


class EmployeeAssignmentCount(BaseModel):
    employee_id: uuid.UUID
    employee_name: str
    email: str
    assigned_count: int


class RawLeadImportResponse(BaseModel):
    batch_id: uuid.UUID
    file_name: str
    source_label: Optional[str] = None
    assignment_status: str
    total_rows: int
    imported_count: int
    duplicate_skipped_count: int
    failed_count: int
    assignment_breakdown: List[EmployeeAssignmentCount] = []
    unassigned_count: int = 0
    skipped_duplicates: List[RawLeadRowIssue] = []
    errors: List[RawLeadRowIssue] = []


# ----------------------------------------------------
# Assignment & Review Schemas
# ----------------------------------------------------

class RawLeadAssignmentOverride(BaseModel):
    lead_id: uuid.UUID
    assigned_to: Optional[uuid.UUID] = Field(
        None,
        description="Employee UUID to assign, or null to unassign",
    )


class RawLeadBatchAssignmentsUpdateRequest(BaseModel):
    overrides: Optional[List[RawLeadAssignmentOverride]] = Field(
        None,
        description="Explicit per-lead assignment changes",
    )
    transfer_from_employee_id: Optional[uuid.UUID] = Field(
        None,
        description="Move all leads in this batch currently assigned to this employee",
    )
    transfer_to_employee_id: Optional[uuid.UUID] = Field(
        None,
        description="Target employee UUID for transfer (or null to unassign)",
    )
    recalculate_mode: Optional[AssignmentModeEnum] = Field(
        None,
        description="Re-distribute leads in this batch: 'round_robin', 'single', or 'unassigned'",
    )
    assigned_to: Optional[uuid.UUID] = Field(
        None,
        description="Single employee UUID when recalculate_mode='single'",
    )
    employee_ids: Optional[List[uuid.UUID]] = Field(
        None,
        description="Target employee UUIDs when recalculate_mode='round_robin' (defaults to all active employees)",
    )
    only_unassigned: bool = Field(
        False,
        description="When using recalculate_mode, apply only to currently unassigned leads in the batch",
    )


class RawLeadBatchConfirmRequest(BaseModel):
    overrides: Optional[List[RawLeadAssignmentOverride]] = Field(
        None,
        description="Optional final per-lead assignment overrides applied right before confirming",
    )


class RawLeadBulkAssignRequest(BaseModel):
    lead_ids: Optional[List[uuid.UUID]] = Field(
        None,
        description="Specific raw lead UUIDs to assign/reassign",
    )
    batch_id: Optional[uuid.UUID] = Field(
        None,
        description="Alternatively target leads in a specific batch",
    )
    only_unassigned: bool = Field(
        True,
        description="When targeting batch_id, assign only unassigned leads unless set to false",
    )
    assignment_mode: AssignmentModeEnum = Field(
        AssignmentModeEnum.SINGLE,
        description="'single', 'round_robin', or 'unassigned'",
    )
    assigned_to: Optional[uuid.UUID] = Field(
        None,
        description="Target employee UUID when assignment_mode='single'",
    )
    employee_ids: Optional[List[uuid.UUID]] = Field(
        None,
        description="Target employee UUIDs when assignment_mode='round_robin' (defaults to all active employees)",
    )


class RawLeadStatusUpdateRequest(BaseModel):
    status: RawLeadStatusEnum = Field(..., description="Updated calling status")
    remarks: Optional[str] = Field(None, description="Call notes or remarks")


# ----------------------------------------------------
# Batch & Lead Read Responses
# ----------------------------------------------------

class RawLeadBatchResponse(BaseModel):
    id: uuid.UUID
    file_name: str
    source_label: Optional[str] = None
    assignment_status: str
    total_rows: int
    imported_count: int
    duplicate_skipped_count: int
    failed_count: int
    uploaded_by: RawLeadUserSummary
    confirmed_by: Optional[RawLeadUserSummary] = None
    confirmed_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class RawLeadResponse(BaseModel):
    id: uuid.UUID
    batch_id: uuid.UUID
    batch_file_name: str
    batch_assignment_status: str
    name: str
    address: Optional[str] = None
    mobile_no: str
    normalized_mobile: str
    extra_data: Optional[Dict[str, Any]] = None
    status: str
    remarks: Optional[str] = None
    assigned_to: Optional[RawLeadUserSummary] = None
    assigned_by: Optional[RawLeadUserSummary] = None
    assigned_at: Optional[datetime] = None
    converted_submission_id: Optional[uuid.UUID] = None
    created_at: datetime
    updated_at: datetime


class RawLeadListResponse(BaseModel):
    items: List[RawLeadResponse]
    total: int
    page: int
    limit: int
    total_pages: int


class RawLeadBatchReviewResponse(BaseModel):
    batch_id: uuid.UUID
    file_name: str
    source_label: Optional[str] = None
    assignment_status: str
    total_rows: int
    imported_count: int
    duplicate_skipped_count: int
    failed_count: int
    assignment_breakdown: List[EmployeeAssignmentCount] = []
    unassigned_count: int = 0
    confirmed_by: Optional[RawLeadUserSummary] = None
    confirmed_at: Optional[datetime] = None
    created_at: datetime
    items: List[RawLeadResponse] = []
    total: int
    page: int
    limit: int
    total_pages: int
