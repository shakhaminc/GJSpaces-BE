import uuid
from typing import List, Optional
from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models.user import User
from app.schemas.raw_lead import (
    AssignmentModeEnum,
    BatchAssignmentStatusEnum,
    DuplicatePolicyEnum,
    RawLeadBatchAssignmentsUpdateRequest,
    RawLeadBatchConfirmRequest,
    RawLeadBatchResponse,
    RawLeadBatchReviewResponse,
    RawLeadBulkAssignRequest,
    RawLeadImportResponse,
    RawLeadListResponse,
    RawLeadResponse,
    RawLeadStatusEnum,
    RawLeadStatusUpdateRequest,
)
from app.schemas.user import RoleNameEnum
from app.services.raw_lead_service import (
    bulk_assign_raw_leads,
    confirm_batch_assignments,
    get_batch_review,
    get_raw_lead_detail,
    import_raw_leads_csv,
    list_batches,
    list_raw_leads,
    soft_delete_raw_lead,
    update_batch_assignments,
    update_raw_lead_status,
)

router = APIRouter(prefix="/raw-leads", tags=["Raw Leads CSV Import & Assignment"])

ADMIN_OR_MANAGER = [RoleNameEnum.SUPER_ADMIN, RoleNameEnum.MANAGER]
ALL_CRM_ROLES = [RoleNameEnum.SUPER_ADMIN, RoleNameEnum.MANAGER, RoleNameEnum.EMPLOYEE]


def _parse_employee_id_list(raw_items: Optional[List[str]]) -> Optional[List[uuid.UUID]]:
    if not raw_items:
        return None
    parsed: List[uuid.UUID] = []
    for entry in raw_items:
        for part in str(entry).split(","):
            cleaned = part.strip()
            if not cleaned:
                continue
            try:
                parsed.append(uuid.UUID(cleaned))
            except ValueError:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid employee UUID '{cleaned}' in employee_ids.",
                )
    return parsed or None


@router.post(
    "/import",
    response_model=RawLeadImportResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Import raw leads from a CSV or Excel (.xlsx) file (Super Admin / Manager only)",
)
async def import_csv_raw_leads(
    file: UploadFile = File(..., description="CSV or Excel (.xlsx) file containing NAME, ADDRESS, MOBILE NO"),
    source_label: Optional[str] = Form(None, description="Optional label/tag for this import batch"),
    assignment_mode: AssignmentModeEnum = Form(
        AssignmentModeEnum.ROUND_ROBIN,
        description="Initial assignment mode: 'round_robin' (default, auto-assigns across active employees), 'single', or 'unassigned'",
    ),
    assigned_to: Optional[uuid.UUID] = Form(
        None,
        description="Target employee UUID when assignment_mode='single'",
    ),
    employee_ids: Optional[List[str]] = Form(
        None,
        description="Optional list (or comma-separated string) of employee UUIDs for round_robin",
    ),
    duplicate_policy: DuplicatePolicyEnum = Form(
        DuplicatePolicyEnum.SKIP,
        description="'skip' (default) skips duplicate mobile numbers; 'allow' imports all valid rows",
    ),
    current_user: User = Depends(require_roles(ADMIN_OR_MANAGER)),
    db: AsyncSession = Depends(get_db),
):
    """
    Imports raw leads from a CSV file into a `pending_review` batch.
    Leads remain hidden from Employees until reviewed and confirmed via `POST /raw-leads/batches/{batch_id}/confirm`.
    """
    parsed_emp_ids = _parse_employee_id_list(employee_ids)
    return await import_raw_leads_csv(
        db=db,
        current_user=current_user,
        file=file,
        source_label=source_label,
        assignment_mode=assignment_mode,
        assigned_to=assigned_to,
        employee_ids=parsed_emp_ids,
        duplicate_policy=duplicate_policy,
    )


@router.get(
    "/batches",
    response_model=List[RawLeadBatchResponse],
    summary="List CSV import batches (Super Admin / Manager only)",
)
async def list_raw_lead_batches(
    assignment_status: Optional[BatchAssignmentStatusEnum] = Query(
        None, description="Filter by 'pending_review' or 'confirmed'"
    ),
    current_user: User = Depends(require_roles(ADMIN_OR_MANAGER)),
    db: AsyncSession = Depends(get_db),
):
    """Lists uploaded raw lead CSV batches with import counts and review status."""
    return await list_batches(db, assignment_status=assignment_status)


@router.get(
    "/batches/{batch_id}/review",
    response_model=RawLeadBatchReviewResponse,
    summary="Review batch assignments before confirming (Super Admin / Manager only)",
)
async def review_raw_lead_batch(
    batch_id: uuid.UUID,
    assigned_to: Optional[uuid.UUID] = Query(None, description="Filter leads assigned to a specific employee"),
    unassigned: Optional[bool] = Query(None, description="If true, show only unassigned leads"),
    search: Optional[str] = Query(None, description="Search by name, mobile, or address"),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    current_user: User = Depends(require_roles(ADMIN_OR_MANAGER)),
    db: AsyncSession = Depends(get_db),
):
    """Returns per-employee assignment counts and paginated leads in the batch for review."""
    return await get_batch_review(
        db=db,
        batch_id=batch_id,
        assigned_to=assigned_to,
        unassigned=unassigned,
        search=search,
        page=page,
        limit=limit,
    )


@router.patch(
    "/batches/{batch_id}/assignments",
    response_model=RawLeadBatchReviewResponse,
    summary="Modify batch assignments during review (Super Admin / Manager only)",
)
async def adjust_batch_assignments(
    batch_id: uuid.UUID,
    payload: RawLeadBatchAssignmentsUpdateRequest,
    current_user: User = Depends(require_roles(ADMIN_OR_MANAGER)),
    db: AsyncSession = Depends(get_db),
):
    """
    Allows Super Admin or Manager to adjust lead assignments in a batch using individual overrides,
    employee-to-employee transfers, or re-distribution before confirming.
    """
    return await update_batch_assignments(db, batch_id, current_user, payload)


@router.post(
    "/batches/{batch_id}/confirm",
    response_model=RawLeadBatchReviewResponse,
    summary="Confirm and release batch assignments to Employees (Super Admin / Manager only)",
)
async def confirm_raw_lead_batch(
    batch_id: uuid.UUID,
    payload: Optional[RawLeadBatchConfirmRequest] = Body(default=None),
    current_user: User = Depends(require_roles(ADMIN_OR_MANAGER)),
    db: AsyncSession = Depends(get_db),
):
    """Marks a batch as `confirmed` so assigned Employees can view and work on their leads."""
    return await confirm_batch_assignments(db, batch_id, current_user, payload)


@router.patch(
    "/assign",
    summary="Bulk assign or reassign raw leads (Super Admin / Manager only)",
)
async def assign_raw_leads(
    payload: RawLeadBulkAssignRequest,
    current_user: User = Depends(require_roles(ADMIN_OR_MANAGER)),
    db: AsyncSession = Depends(get_db),
):
    """Assigns or reassigns specific `lead_ids` or leads in a `batch_id` to active Employee(s)."""
    return await bulk_assign_raw_leads(db, current_user, payload)


@router.get(
    "",
    response_model=RawLeadListResponse,
    summary="List raw leads (scoped by role)",
)
async def get_raw_leads(
    batch_id: Optional[uuid.UUID] = Query(None, description="Filter by batch UUID"),
    assigned_to: Optional[uuid.UUID] = Query(None, description="Filter by employee UUID (Admin/Manager)"),
    unassigned: Optional[bool] = Query(None, description="Filter unassigned leads (Admin/Manager)"),
    status: Optional[RawLeadStatusEnum] = Query(None, description="Filter by calling status"),
    assignment_status: Optional[BatchAssignmentStatusEnum] = Query(
        None, description="Filter by batch status ('pending_review' or 'confirmed', Admin/Manager)"
    ),
    search: Optional[str] = Query(None, description="Search by name, mobile number, or address"),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    current_user: User = Depends(require_roles(ALL_CRM_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    """
    Lists raw leads.
    Employees see only leads assigned to them from confirmed batches.
    Super Admins and Managers see all raw leads.
    """
    return await list_raw_leads(
        db=db,
        current_user=current_user,
        batch_id=batch_id,
        assigned_to=assigned_to,
        unassigned=unassigned,
        lead_status=status.value if status else None,
        assignment_status=assignment_status,
        search=search,
        page=page,
        limit=limit,
    )


@router.get(
    "/{lead_id}",
    response_model=RawLeadResponse,
    summary="Get raw lead details",
)
async def get_raw_lead(
    lead_id: uuid.UUID,
    current_user: User = Depends(require_roles(ALL_CRM_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    """Retrieves a single raw lead. Employees can view only confirmed leads assigned to them."""
    return await get_raw_lead_detail(db, lead_id, current_user)


@router.patch(
    "/{lead_id}/status",
    response_model=RawLeadResponse,
    summary="Update raw lead calling status and remarks",
)
async def update_lead_calling_status(
    lead_id: uuid.UUID,
    payload: RawLeadStatusUpdateRequest,
    current_user: User = Depends(require_roles(ALL_CRM_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    """Updates calling outcome (`status`, `remarks`). Employees can update only their confirmed assigned leads."""
    return await update_raw_lead_status(db, lead_id, current_user, payload)


@router.delete(
    "/{lead_id}",
    status_code=status.HTTP_200_OK,
    summary="Soft-delete a raw lead (Super Admin only)",
)
async def delete_raw_lead(
    lead_id: uuid.UUID,
    current_user: User = Depends(require_roles([RoleNameEnum.SUPER_ADMIN])),
    db: AsyncSession = Depends(get_db),
):
    """Super Admin endpoint to soft-delete a raw lead."""
    await soft_delete_raw_lead(db, lead_id)
    return {
        "status": "success",
        "message": f"Raw lead '{lead_id}' has been soft-deleted successfully.",
    }
