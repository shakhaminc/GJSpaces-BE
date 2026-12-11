import uuid
from typing import Optional
from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models.user import User
from app.schemas.submission import (
    DuplicateCheckResponse,
    SubmissionCreateRequest,
    SubmissionDetailResponse,
    SubmissionListResponse,
    SubmissionUpdateRequest,
)
from app.schemas.user import RoleNameEnum
from app.services.submission_service import (
    create_or_override_submission,
    find_duplicate_submissions_by_phone,
    get_submission_detail,
    list_submissions,
    soft_delete_submission,
    update_submission,
)

router = APIRouter(prefix="/crm/submissions", tags=["CRM Form Submissions"])

ALL_CRM_ROLES = [RoleNameEnum.SUPER_ADMIN, RoleNameEnum.MANAGER, RoleNameEnum.EMPLOYEE]


@router.get(
    "/check-duplicate",
    response_model=DuplicateCheckResponse,
    summary="Check if a phone number already exists in CRM",
)
async def check_duplicate_phone(
    phone: str = Query(..., min_length=7, description="Phone number to check for duplicates"),
    form_id: Optional[uuid.UUID] = Query(None, description="Optional form UUID filter"),
    current_user: User = Depends(require_roles(ALL_CRM_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    """Checks for existing CRM submissions with the same normalized phone number before submitting."""
    return await find_duplicate_submissions_by_phone(
        db=db,
        phone=phone,
        current_user=current_user,
        form_id=form_id,
        override_form_id=form_id,
    )


@router.post(
    "",
    response_model=SubmissionDetailResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        200: {"model": SubmissionDetailResponse, "description": "Existing submission overridden"},
        409: {"model": DuplicateCheckResponse, "description": "Duplicate phone detected; choose 'override' or 'add_new'"},
    },
    summary="Submit a CRM form (or override/add_new on duplicate phone)",
)
async def submit_crm_form(
    payload: SubmissionCreateRequest,
    response: Response,
    current_user: User = Depends(require_roles(ALL_CRM_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    """
    Validates and saves a dynamic form submission into the database.
    If a duplicate phone number is detected and `duplicate_action='check'` (default),
    returns HTTP 409 with matching records and `prompt_options: ['override', 'add_new']`.
    """
    result, duplicate_warning = await create_or_override_submission(db, current_user, payload)
    if duplicate_warning is not None:
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content=jsonable_encoder(duplicate_warning),
        )

    if result and result.action_taken == "overridden":
        response.status_code = status.HTTP_200_OK
    return result


@router.get(
    "",
    response_model=SubmissionListResponse,
    summary="List CRM form submissions (scoped by role)",
)
async def get_crm_submissions(
    form_id: Optional[uuid.UUID] = Query(None, description="Filter by form UUID"),
    form_type: Optional[str] = Query(None, description="Filter by form_type (e.g. lead_form, loan_form, project_form)"),
    search: Optional[str] = Query(None, description="Search across primary name, phone, and field values"),
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(20, ge=1, le=100, description="Page size"),
    current_user: User = Depends(require_roles(ALL_CRM_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    """
    Retrieves paginated form submissions.
    Employees see only submissions they created or are assigned to.
    Managers and Super Admins see all submissions.
    """
    return await list_submissions(
        db=db,
        current_user=current_user,
        form_id=form_id,
        form_type=form_type,
        search=search,
        page=page,
        limit=limit,
    )


@router.get(
    "/{submission_id}",
    response_model=SubmissionDetailResponse,
    summary="Get full CRM submission details",
)
async def get_crm_submission_by_id(
    submission_id: uuid.UUID,
    current_user: User = Depends(require_roles(ALL_CRM_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    """Retrieves all submitted field values for a submission."""
    return await get_submission_detail(db, submission_id, current_user)


@router.put(
    "/{submission_id}",
    response_model=SubmissionDetailResponse,
    summary="Edit submitted CRM form values",
)
async def edit_crm_submission(
    submission_id: uuid.UUID,
    payload: SubmissionUpdateRequest,
    current_user: User = Depends(require_roles(ALL_CRM_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    """Allows Employees to edit their own/assigned submissions, and Managers/Super Admins to edit any."""
    return await update_submission(db, submission_id, current_user, payload)


@router.delete(
    "/{submission_id}",
    status_code=status.HTTP_200_OK,
    summary="Soft-delete a CRM submission (Super Admin only)",
)
async def delete_crm_submission(
    submission_id: uuid.UUID,
    current_user: User = Depends(require_roles([RoleNameEnum.SUPER_ADMIN])),
    db: AsyncSession = Depends(get_db),
):
    """Super Admin endpoint to soft-delete a CRM submission."""
    await soft_delete_submission(db, submission_id)
    return {
        "status": "success",
        "message": f"Submission '{submission_id}' has been soft-deleted successfully.",
    }
