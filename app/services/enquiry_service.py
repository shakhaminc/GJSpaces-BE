import math
import uuid
from typing import Any, List, Optional, Tuple, Type, TypeVar
from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.enquiry import ConsultationEnquiry, LoanEnquiry
from app.schemas.enquiry import (
    ConsultationEnquiryCreate,
    ConsultationEnquiryListResponse,
    ConsultationEnquiryResponse,
    EnquiryCreateResponse,
    EnquiryStatusEnum,
    LoanEnquiryCreate,
    LoanEnquiryListResponse,
    LoanEnquiryResponse,
    NotificationStatus,
)
from app.services.email_service import (
    dispatch_background_email,
    send_enquiry_admin_notification_email,
    send_enquiry_client_confirmation_email,
)

TEnquiry = TypeVar("TEnquiry", ConsultationEnquiry, LoanEnquiry)


# ==============================================================================
# Helpers: Notification Dispatch & Serialization
# ==============================================================================

def _smtp_is_configured() -> bool:
    return bool(settings.SMTP_SERVER and settings.SMTP_USERNAME and settings.SMTP_PASSWORD)


def _dispatch_enquiry_emails(
    admin_recipient: Optional[str],
    client_email: Optional[str],
    enquiry_title: str,
    enquiry_id: uuid.UUID,
    client_name: str,
    details: List[Tuple[str, Optional[str]]],
) -> NotificationStatus:
    smtp_ready = _smtp_is_configured()
    enquiry_id_str = str(enquiry_id)

    if not smtp_ready or not admin_recipient or not admin_recipient.strip():
        admin_status = "skipped_not_configured"
    else:
        dispatch_background_email(
            send_enquiry_admin_notification_email(
                to_email=admin_recipient.strip(),
                enquiry_title=enquiry_title,
                enquiry_id=enquiry_id_str,
                client_name=client_name,
                details=details,
            )
        )
        admin_status = "queued"

    if not client_email:
        client_status = "skipped_no_email"
    elif not smtp_ready:
        client_status = "skipped_not_configured"
    else:
        dispatch_background_email(
            send_enquiry_client_confirmation_email(
                to_email=client_email,
                client_name=client_name,
                enquiry_title=enquiry_title,
                enquiry_id=enquiry_id_str,
            )
        )
        client_status = "queued"

    return NotificationStatus(adminEmailStatus=admin_status, clientEmailStatus=client_status)


def _serialize_consultation(obj: ConsultationEnquiry) -> ConsultationEnquiryResponse:
    return ConsultationEnquiryResponse(
        id=obj.id,
        fullName=obj.full_name,
        phone=obj.phone,
        service=obj.service,
        email=obj.email,
        location=obj.location,
        budget=obj.budget,
        description=obj.description,
        agreePrivacy=obj.agree_privacy,
        status=obj.status,
        createdAt=obj.created_at,
        updatedAt=obj.updated_at,
    )


def _serialize_loan(obj: LoanEnquiry) -> LoanEnquiryResponse:
    return LoanEnquiryResponse(
        id=obj.id,
        fullName=obj.full_name,
        mobileNumber=obj.mobile_number,
        email=obj.email,
        city=obj.city,
        loanRequirement=obj.loan_requirement,
        loanAmount=obj.loan_amount,
        employmentType=obj.employment_type,
        agreeConsent=obj.agree_consent,
        status=obj.status,
        createdAt=obj.created_at,
        updatedAt=obj.updated_at,
    )


# ==============================================================================
# Public Submission Services
# ==============================================================================

async def create_consultation_enquiry(
    db: AsyncSession, payload: ConsultationEnquiryCreate
) -> EnquiryCreateResponse:
    record = ConsultationEnquiry(
        id=uuid.uuid4(),
        full_name=payload.fullName,
        phone=payload.phone,
        service=payload.service,
        email=str(payload.email) if payload.email else None,
        location=payload.location,
        budget=payload.budget,
        description=payload.description,
        agree_privacy=payload.agreePrivacy,
        status=EnquiryStatusEnum.NEW.value,
    )
    db.add(record)
    await db.commit()
    await db.refresh(record)

    admin_recipient = settings.TO_EMAIL or settings.ADMIN_EMAIL
    details: List[Tuple[str, Optional[str]]] = [
        ("Full Name", record.full_name),
        ("Phone", record.phone),
        ("Email", record.email),
        ("Service", record.service),
        ("Location", record.location),
        ("Budget", record.budget),
        ("Description", record.description),
    ]
    notifications = _dispatch_enquiry_emails(
        admin_recipient=admin_recipient,
        client_email=record.email,
        enquiry_title="Real Estate Consultation Enquiry",
        enquiry_id=record.id,
        client_name=record.full_name,
        details=details,
    )

    return EnquiryCreateResponse(
        success=True,
        enquiryId=record.id,
        message="Thank you for your enquiry! Our team will contact you shortly.",
        notifications=notifications,
        createdAt=record.created_at,
    )


async def create_loan_enquiry(
    db: AsyncSession, payload: LoanEnquiryCreate
) -> EnquiryCreateResponse:
    record = LoanEnquiry(
        id=uuid.uuid4(),
        full_name=payload.fullName,
        mobile_number=payload.mobileNumber,
        email=str(payload.email) if payload.email else None,
        city=payload.city,
        loan_requirement=payload.loanRequirement,
        loan_amount=payload.loanAmount,
        employment_type=payload.employmentType,
        agree_consent=payload.agreeConsent,
        status=EnquiryStatusEnum.NEW.value,
    )
    db.add(record)
    await db.commit()
    await db.refresh(record)

    loan_recipient = settings.LOAN_ENQUIRY_EMAIL or settings.TO_EMAIL or settings.ADMIN_EMAIL
    details: List[Tuple[str, Optional[str]]] = [
        ("Full Name", record.full_name),
        ("Mobile Number", record.mobile_number),
        ("Email", record.email),
        ("City", record.city),
        ("Loan Requirement", record.loan_requirement),
        ("Loan Amount", record.loan_amount),
        ("Employment Type", record.employment_type),
    ]
    notifications = _dispatch_enquiry_emails(
        admin_recipient=loan_recipient,
        client_email=record.email,
        enquiry_title="Loan Enquiry",
        enquiry_id=record.id,
        client_name=record.full_name,
        details=details,
    )

    return EnquiryCreateResponse(
        success=True,
        enquiryId=record.id,
        message="Thank you for your enquiry! Our team will contact you shortly.",
        notifications=notifications,
        createdAt=record.created_at,
    )


# ==============================================================================
# Admin Query & Status Services
# ==============================================================================

async def _find_enquiry_by_id(
    db: AsyncSession, model_cls: Type[TEnquiry], enquiry_id: uuid.UUID, label: str
) -> TEnquiry:
    stmt = select(model_cls).where((model_cls.id == enquiry_id) & (model_cls.is_deleted == False))
    obj = (await db.execute(stmt)).scalar_one_or_none()
    if not obj:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"{label} '{enquiry_id}' was not found.",
        )
    return obj


async def list_consultation_enquiries(
    db: AsyncSession,
    service: Optional[str] = None,
    budget: Optional[str] = None,
    enquiry_status: Optional[EnquiryStatusEnum] = None,
    search: Optional[str] = None,
    page: int = 1,
    limit: int = 20,
) -> ConsultationEnquiryListResponse:
    filters: List[Any] = [ConsultationEnquiry.is_deleted == False]
    if service and service.strip():
        filters.append(ConsultationEnquiry.service.ilike(f"%{service.strip()}%"))
    if budget and budget.strip():
        filters.append(ConsultationEnquiry.budget == budget.strip())
    if enquiry_status is not None:
        filters.append(ConsultationEnquiry.status == enquiry_status.value)
    if search and search.strip():
        term = f"%{search.strip()}%"
        filters.append(
            or_(
                ConsultationEnquiry.full_name.ilike(term),
                ConsultationEnquiry.phone.ilike(term),
                ConsultationEnquiry.email.ilike(term),
                ConsultationEnquiry.location.ilike(term),
            )
        )

    total = (await db.execute(select(func.count(ConsultationEnquiry.id)).where(*filters))).scalar() or 0
    offset = (page - 1) * limit
    stmt = (
        select(ConsultationEnquiry)
        .where(*filters)
        .order_by(ConsultationEnquiry.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    rows = list((await db.execute(stmt)).scalars().all())
    total_pages = math.ceil(total / limit) if total > 0 else 1

    return ConsultationEnquiryListResponse(
        items=[_serialize_consultation(r) for r in rows],
        total=total,
        page=page,
        limit=limit,
        totalPages=total_pages,
    )


async def get_consultation_enquiry(
    db: AsyncSession, enquiry_id: uuid.UUID
) -> ConsultationEnquiryResponse:
    obj = await _find_enquiry_by_id(db, ConsultationEnquiry, enquiry_id, "Consultation enquiry")
    return _serialize_consultation(obj)


async def update_consultation_status(
    db: AsyncSession, enquiry_id: uuid.UUID, new_status: EnquiryStatusEnum
) -> ConsultationEnquiryResponse:
    obj = await _find_enquiry_by_id(db, ConsultationEnquiry, enquiry_id, "Consultation enquiry")
    obj.status = new_status.value
    await db.commit()
    await db.refresh(obj)
    return _serialize_consultation(obj)


async def list_loan_enquiries(
    db: AsyncSession,
    loan_requirement: Optional[str] = None,
    loan_amount: Optional[str] = None,
    employment_type: Optional[str] = None,
    city: Optional[str] = None,
    enquiry_status: Optional[EnquiryStatusEnum] = None,
    search: Optional[str] = None,
    page: int = 1,
    limit: int = 20,
) -> LoanEnquiryListResponse:
    filters: List[Any] = [LoanEnquiry.is_deleted == False]
    if loan_requirement and loan_requirement.strip():
        filters.append(LoanEnquiry.loan_requirement == loan_requirement.strip())
    if loan_amount and loan_amount.strip():
        filters.append(LoanEnquiry.loan_amount == loan_amount.strip())
    if employment_type and employment_type.strip():
        filters.append(LoanEnquiry.employment_type == employment_type.strip())
    if city and city.strip():
        filters.append(LoanEnquiry.city.ilike(f"%{city.strip()}%"))
    if enquiry_status is not None:
        filters.append(LoanEnquiry.status == enquiry_status.value)
    if search and search.strip():
        term = f"%{search.strip()}%"
        filters.append(
            or_(
                LoanEnquiry.full_name.ilike(term),
                LoanEnquiry.mobile_number.ilike(term),
                LoanEnquiry.email.ilike(term),
                LoanEnquiry.city.ilike(term),
            )
        )

    total = (await db.execute(select(func.count(LoanEnquiry.id)).where(*filters))).scalar() or 0
    offset = (page - 1) * limit
    stmt = (
        select(LoanEnquiry)
        .where(*filters)
        .order_by(LoanEnquiry.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    rows = list((await db.execute(stmt)).scalars().all())
    total_pages = math.ceil(total / limit) if total > 0 else 1

    return LoanEnquiryListResponse(
        items=[_serialize_loan(r) for r in rows],
        total=total,
        page=page,
        limit=limit,
        totalPages=total_pages,
    )


async def get_loan_enquiry(db: AsyncSession, enquiry_id: uuid.UUID) -> LoanEnquiryResponse:
    obj = await _find_enquiry_by_id(db, LoanEnquiry, enquiry_id, "Loan enquiry")
    return _serialize_loan(obj)


async def update_loan_status(
    db: AsyncSession, enquiry_id: uuid.UUID, new_status: EnquiryStatusEnum
) -> LoanEnquiryResponse:
    obj = await _find_enquiry_by_id(db, LoanEnquiry, enquiry_id, "Loan enquiry")
    obj.status = new_status.value
    await db.commit()
    await db.refresh(obj)
    return _serialize_loan(obj)
