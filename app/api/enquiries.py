import uuid
from typing import Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models.user import User
from app.schemas.enquiry import (
    ConsultationEnquiryCreate,
    ConsultationEnquiryListResponse,
    ConsultationEnquiryResponse,
    EnquiryCreateResponse,
    EnquiryStatusEnum,
    EnquiryStatusUpdateRequest,
    LoanEnquiryCreate,
    LoanEnquiryListResponse,
    LoanEnquiryResponse,
)
from app.schemas.user import RoleNameEnum
from app.services.enquiry_service import (
    create_consultation_enquiry,
    create_loan_enquiry,
    get_consultation_enquiry,
    get_loan_enquiry,
    list_consultation_enquiries,
    list_loan_enquiries,
    update_consultation_status,
    update_loan_status,
)

router = APIRouter(prefix="/enquiries", tags=["Website Enquiries"])


# ==============================================================================
# Public Website Submission Endpoints
# ==============================================================================

@router.post(
    "/consultation",
    response_model=EnquiryCreateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a Real Estate Consultation Enquiry (Public)",
)
async def submit_consultation_enquiry(
    payload: ConsultationEnquiryCreate,
    db: AsyncSession = Depends(get_db),
):
    """
    Public endpoint for Real Estate Consultation enquiries.
    Saves enquiry with UUID, emails admin details, and notifies user if email is provided.
    """
    return await create_consultation_enquiry(db, payload)


@router.post(
    "/loan",
    response_model=EnquiryCreateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a Loan Enquiry (Public)",
)
async def submit_loan_enquiry(
    payload: LoanEnquiryCreate,
    db: AsyncSession = Depends(get_db),
):
    """
    Public endpoint for Loan enquiries.
    Saves enquiry with UUID, emails `LOAN_ENQUIRY_EMAIL` details, and notifies user if email is provided.
    """
    return await create_loan_enquiry(db, payload)


# ==============================================================================
# Admin Endpoints (Super Admin)
# ==============================================================================

@router.get(
    "/consultation",
    response_model=ConsultationEnquiryListResponse,
    summary="List Real Estate Consultation Enquiries (Admin only)",
)
async def admin_list_consultation_enquiries(
    service: Optional[str] = Query(None, description="Filter by service"),
    budget: Optional[str] = Query(None, description="Filter by budget"),
    status: Optional[EnquiryStatusEnum] = Query(None, description="Filter by enquiry status"),
    search: Optional[str] = Query(None, description="Search across enquiryId, fullName, phone, email, location"),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    current_user: User = Depends(require_roles([RoleNameEnum.SUPER_ADMIN])),
    db: AsyncSession = Depends(get_db),
):
    return await list_consultation_enquiries(
        db=db,
        service=service,
        budget=budget,
        enquiry_status=status,
        search=search,
        page=page,
        limit=limit,
    )


@router.get(
    "/consultation/{enquiry_id}",
    response_model=ConsultationEnquiryResponse,
    summary="Get Real Estate Consultation Enquiry details (Admin only)",
)
async def admin_get_consultation_enquiry(
    enquiry_id: uuid.UUID,
    current_user: User = Depends(require_roles([RoleNameEnum.SUPER_ADMIN])),
    db: AsyncSession = Depends(get_db),
):
    """Retrieves a consultation enquiry by UUID."""
    return await get_consultation_enquiry(db, enquiry_id)


@router.patch(
    "/consultation/{enquiry_id}/status",
    response_model=ConsultationEnquiryResponse,
    summary="Update Real Estate Consultation Enquiry status (Admin only)",
)
async def admin_update_consultation_status(
    enquiry_id: uuid.UUID,
    payload: EnquiryStatusUpdateRequest,
    current_user: User = Depends(require_roles([RoleNameEnum.SUPER_ADMIN])),
    db: AsyncSession = Depends(get_db),
):
    return await update_consultation_status(db, enquiry_id, payload.status)


@router.get(
    "/loan",
    response_model=LoanEnquiryListResponse,
    summary="List Loan Enquiries (Admin only)",
)
async def admin_list_loan_enquiries(
    loan_requirement: Optional[str] = Query(None, description="Filter by loanRequirement"),
    loan_amount: Optional[str] = Query(None, description="Filter by loanAmount"),
    employment_type: Optional[str] = Query(None, description="Filter by employmentType"),
    city: Optional[str] = Query(None, description="Filter by city"),
    status: Optional[EnquiryStatusEnum] = Query(None, description="Filter by enquiry status"),
    search: Optional[str] = Query(None, description="Search across enquiryId, fullName, mobileNumber, email, city"),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    current_user: User = Depends(require_roles([RoleNameEnum.SUPER_ADMIN])),
    db: AsyncSession = Depends(get_db),
):
    return await list_loan_enquiries(
        db=db,
        loan_requirement=loan_requirement,
        loan_amount=loan_amount,
        employment_type=employment_type,
        city=city,
        enquiry_status=status,
        search=search,
        page=page,
        limit=limit,
    )


@router.get(
    "/loan/{enquiry_id}",
    response_model=LoanEnquiryResponse,
    summary="Get Loan Enquiry details (Admin only)",
)
async def admin_get_loan_enquiry(
    enquiry_id: uuid.UUID,
    current_user: User = Depends(require_roles([RoleNameEnum.SUPER_ADMIN])),
    db: AsyncSession = Depends(get_db),
):
    """Retrieves a loan enquiry by UUID."""
    return await get_loan_enquiry(db, enquiry_id)


@router.patch(
    "/loan/{enquiry_id}/status",
    response_model=LoanEnquiryResponse,
    summary="Update Loan Enquiry status (Admin only)",
)
async def admin_update_loan_status(
    enquiry_id: uuid.UUID,
    payload: EnquiryStatusUpdateRequest,
    current_user: User = Depends(require_roles([RoleNameEnum.SUPER_ADMIN])),
    db: AsyncSession = Depends(get_db),
):
    return await update_loan_status(db, enquiry_id, payload.status)
