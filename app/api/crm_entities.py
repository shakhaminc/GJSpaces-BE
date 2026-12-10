import math
import uuid
from datetime import date
from typing import Any, Callable, Dict, List, Optional, Type, TypeVar
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models.crm_entities import (
    CommercialProject,
    Lead,
    Loan,
    Plotting,
    Project,
)
from app.models.user import User
from app.schemas.crm_entities import (
    CommercialProjectResponse,
    ConfigBadge,
    DynamicRecordsListResponse,
    LeadResponse,
    LoanResponse,
    PaginatedDomainListResponse,
    PlottingResponse,
    ProjectResponse,
)
from app.schemas.submission import SubmissionUserSummary
from app.schemas.user import RoleNameEnum
from app.services.dynamic_table_service import get_dynamic_record, list_dynamic_records

router = APIRouter(tags=["CRM Domain Records"])

ALL_CRM_ROLES = [RoleNameEnum.SUPER_ADMIN, RoleNameEnum.MANAGER, RoleNameEnum.EMPLOYEE]
TModel = TypeVar("TModel", Lead, Project, Plotting, CommercialProject, Loan)


def _is_privileged(user: User) -> bool:
    role_name = user.role.role_name if user.role else ""
    return role_name in (RoleNameEnum.SUPER_ADMIN.value, RoleNameEnum.MANAGER.value)


def _serialize_user(user: Optional[User]) -> Optional[SubmissionUserSummary]:
    if not user:
        return None
    return SubmissionUserSummary(
        id=user.id,
        first_name=user.first_name,
        last_name=user.last_name,
        email=user.email,
    )


def _serialize_badge(obj: Optional[Any]) -> Optional[ConfigBadge]:
    if not obj:
        return None
    return ConfigBadge(id=obj.id, name=obj.name)


def _base_domain_dict(rec: Any) -> Dict[str, Any]:
    return {
        "id": rec.id,
        "submission_id": rec.submission_id,
        "form_id": rec.form_id,
        "submitted_by": _serialize_user(rec.submitter),
        "assigned_to": _serialize_user(rec.assignee),
        "extra_fields": rec.extra_fields,
        "created_at": rec.created_at,
        "updated_at": rec.updated_at,
    }


def _serialize_lead(rec: Lead) -> LeadResponse:
    return LeadResponse(
        **_base_domain_dict(rec),
        raw_lead_id=rec.raw_lead_id,
        lead_source=_serialize_badge(rec.lead_source),
        lead_category=_serialize_badge(rec.lead_category),
        lead_status=_serialize_badge(rec.lead_status),
        customer_name=rec.customer_name,
        lead_source_text=rec.lead_source_text,
        customer_contact_no=rec.customer_contact_no,
        normalized_contact=rec.normalized_contact,
        configuration=rec.configuration,
        preferred_location=rec.preferred_location,
        tentative_budget=rec.tentative_budget,
        funding_ready=rec.funding_ready,
        carpet_area=rec.carpet_area,
        residence_type=rec.residence_type,
        current_stay_duration=rec.current_stay_duration,
        possession_timeline=rec.possession_timeline,
        purchasing_purpose=rec.purchasing_purpose,
        occupation=rec.occupation,
        company_name=rec.company_name,
        company_location=rec.company_location,
        designation=rec.designation,
        married=rec.married,
        kids=rec.kids,
        school_details=rec.school_details,
        want_loan=rec.want_loan,
        tentative_loan_amount=rec.tentative_loan_amount,
        preferred_bank_name=rec.preferred_bank_name,
        family_income=rec.family_income,
        car_company=rec.car_company,
        next_call_date=rec.next_call_date,
        comment=rec.comment,
    )


def _serialize_simple_domain(schema_cls: Type[Any]) -> Callable[[Any], Any]:
    def _serializer(rec: Any) -> Any:
        data = _base_domain_dict(rec)
        for field_name in schema_cls.model_fields:
            if field_name not in data and hasattr(rec, field_name):
                data[field_name] = getattr(rec, field_name)
        return schema_cls(**data)
    return _serializer


_serialize_project = _serialize_simple_domain(ProjectResponse)
_serialize_plotting = _serialize_simple_domain(PlottingResponse)
_serialize_commercial = _serialize_simple_domain(CommercialProjectResponse)
_serialize_loan = _serialize_simple_domain(LoanResponse)


async def _list_domain_records(
    db: AsyncSession,
    model_cls: Type[TModel],
    current_user: User,
    extra_filters: List[Any],
    serializer: Callable[[TModel], Any],
    page: int,
    limit: int,
    scope_to_user: bool = True,
) -> PaginatedDomainListResponse:
    filters: List[Any] = [model_cls.is_deleted == False, *extra_filters]
    if scope_to_user and not _is_privileged(current_user):
        filters.append(
            or_(
                model_cls.submitted_by == current_user.id,
                model_cls.assigned_to == current_user.id,
            )
        )

    total = (await db.execute(select(func.count(model_cls.id)).where(*filters))).scalar() or 0
    offset = (page - 1) * limit
    stmt = (
        select(model_cls)
        .where(*filters)
        .order_by(model_cls.updated_at.desc())
        .offset(offset)
        .limit(limit)
    )
    rows = list((await db.execute(stmt)).scalars().all())
    total_pages = math.ceil(total / limit) if total > 0 else 1

    return PaginatedDomainListResponse(
        items=[serializer(r) for r in rows],
        total=total,
        page=page,
        limit=limit,
        total_pages=total_pages,
    )


async def _get_domain_record(
    db: AsyncSession,
    model_cls: Type[TModel],
    record_id: uuid.UUID,
    current_user: User,
    serializer: Callable[[TModel], Any],
    label: str,
    scope_to_user: bool = True,
) -> Any:
    stmt = select(model_cls).where((model_cls.id == record_id) & (model_cls.is_deleted == False))
    rec = (await db.execute(stmt)).scalar_one_or_none()
    if not rec:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"{label} '{record_id}' was not found.",
        )
    if scope_to_user and not _is_privileged(current_user):
        if rec.submitted_by != current_user.id and rec.assigned_to != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"You do not have permission to view this {label.lower()}.",
            )
    return serializer(rec)


# ==============================================================================
# 1. Leads (/leads)
# ==============================================================================

@router.get("/leads", response_model=PaginatedDomainListResponse, summary="List leads from leads table")
async def list_leads(
    preferred_location: Optional[str] = Query(None),
    configuration: Optional[str] = Query(None),
    tentative_budget: Optional[str] = Query(None),
    want_loan: Optional[bool] = Query(None),
    next_call_date: Optional[date] = Query(None),
    lead_status_id: Optional[int] = Query(None),
    lead_category_id: Optional[int] = Query(None),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    current_user: User = Depends(require_roles(ALL_CRM_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    filters: List[Any] = []
    if preferred_location:
        filters.append(Lead.preferred_location == preferred_location.strip())
    if configuration:
        filters.append(Lead.configuration == configuration.strip())
    if tentative_budget:
        filters.append(Lead.tentative_budget == tentative_budget.strip())
    if want_loan is not None:
        filters.append(Lead.want_loan == want_loan)
    if next_call_date is not None:
        filters.append(Lead.next_call_date == next_call_date)
    if lead_status_id is not None:
        filters.append(Lead.lead_status_id == lead_status_id)
    if lead_category_id is not None:
        filters.append(Lead.lead_category_id == lead_category_id)
    if search and search.strip():
        term = f"%{search.strip()}%"
        filters.append(
            or_(
                Lead.customer_name.ilike(term),
                Lead.customer_contact_no.ilike(term),
                Lead.normalized_contact.ilike(term),
                Lead.preferred_location.ilike(term),
            )
        )
    return await _list_domain_records(db, Lead, current_user, filters, _serialize_lead, page, limit)


@router.get("/leads/{lead_id}", response_model=LeadResponse, summary="Get single lead record")
async def get_lead_by_id(
    lead_id: uuid.UUID,
    current_user: User = Depends(require_roles(ALL_CRM_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    return await _get_domain_record(db, Lead, lead_id, current_user, _serialize_lead, "Lead")


# ==============================================================================
# 2. Projects (/projects)
# ==============================================================================

@router.get("/projects", response_model=PaginatedDomainListResponse, summary="List residential projects")
async def list_projects(
    preferred_location: Optional[str] = Query(None),
    builder_name: Optional[str] = Query(None),
    fos_name: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    current_user: User = Depends(require_roles(ALL_CRM_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    filters: List[Any] = []
    if preferred_location:
        filters.append(Project.preferred_location == preferred_location.strip())
    if builder_name:
        filters.append(Project.builder_name.ilike(f"%{builder_name.strip()}%"))
    if fos_name:
        filters.append(Project.fos_name.ilike(f"%{fos_name.strip()}%"))
    if search and search.strip():
        term = f"%{search.strip()}%"
        filters.append(
            or_(
                Project.project_name.ilike(term),
                Project.builder_name.ilike(term),
                Project.rera_number.ilike(term),
                Project.sub_location.ilike(term),
            )
        )
    return await _list_domain_records(
        db,
        Project,
        current_user,
        filters,
        _serialize_project,
        page,
        limit,
        scope_to_user=False,
    )


@router.get("/projects/{project_id}", response_model=ProjectResponse, summary="Get single residential project")
async def get_project_by_id(
    project_id: uuid.UUID,
    current_user: User = Depends(require_roles(ALL_CRM_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    return await _get_domain_record(
        db,
        Project,
        project_id,
        current_user,
        _serialize_project,
        "Project",
        scope_to_user=False,
    )


# ==============================================================================
# 3. Plottings (/plottings)
# ==============================================================================

@router.get("/plottings", response_model=PaginatedDomainListResponse, summary="List plotting projects")
async def list_plottings(
    plotting_type: Optional[str] = Query(None),
    preferred_location: Optional[str] = Query(None),
    investor_deal_available: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    current_user: User = Depends(require_roles(ALL_CRM_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    filters: List[Any] = []
    if plotting_type:
        filters.append(Plotting.plotting_type == plotting_type.strip())
    if preferred_location:
        filters.append(Plotting.preferred_location == preferred_location.strip())
    if investor_deal_available:
        filters.append(Plotting.investor_deal_available == investor_deal_available.strip())
    if search and search.strip():
        term = f"%{search.strip()}%"
        filters.append(
            or_(
                Plotting.fos_name.ilike(term),
                Plotting.preferred_location.ilike(term),
                Plotting.other_builder_projects.ilike(term),
            )
        )
    return await _list_domain_records(db, Plotting, current_user, filters, _serialize_plotting, page, limit)


@router.get("/plottings/{plotting_id}", response_model=PlottingResponse, summary="Get single plotting project")
async def get_plotting_by_id(
    plotting_id: uuid.UUID,
    current_user: User = Depends(require_roles(ALL_CRM_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    return await _get_domain_record(db, Plotting, plotting_id, current_user, _serialize_plotting, "Plotting")


# ==============================================================================
# 4. Commercial Projects (/commercial-projects)
# ==============================================================================

@router.get("/commercial-projects", response_model=PaginatedDomainListResponse, summary="List commercial projects")
async def list_commercial_projects(
    commercial_type: Optional[str] = Query(None),
    preferred_location: Optional[str] = Query(None),
    tentative_roi: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    current_user: User = Depends(require_roles(ALL_CRM_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    filters: List[Any] = []
    if commercial_type:
        filters.append(CommercialProject.commercial_type == commercial_type.strip())
    if preferred_location:
        filters.append(CommercialProject.preferred_location == preferred_location.strip())
    if tentative_roi:
        filters.append(CommercialProject.tentative_roi == tentative_roi.strip())
    if search and search.strip():
        term = f"%{search.strip()}%"
        filters.append(
            or_(
                CommercialProject.project_name.ilike(term),
                CommercialProject.builder_name.ilike(term),
                CommercialProject.location_landmark.ilike(term),
            )
        )
    return await _list_domain_records(
        db, CommercialProject, current_user, filters, _serialize_commercial, page, limit
    )


@router.get(
    "/commercial-projects/{project_id}",
    response_model=CommercialProjectResponse,
    summary="Get single commercial project",
)
async def get_commercial_project_by_id(
    project_id: uuid.UUID,
    current_user: User = Depends(require_roles(ALL_CRM_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    return await _get_domain_record(
        db, CommercialProject, project_id, current_user, _serialize_commercial, "Commercial Project"
    )


# ==============================================================================
# 5. Loans (/loans)
# ==============================================================================

@router.get("/loans", response_model=PaginatedDomainListResponse, summary="List loan leads")
async def list_loans(
    loan_type: Optional[str] = Query(None),
    employment_status: Optional[str] = Query(None),
    next_call_date: Optional[date] = Query(None),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    current_user: User = Depends(require_roles(ALL_CRM_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    filters: List[Any] = []
    if loan_type:
        filters.append(Loan.loan_type == loan_type.strip())
    if employment_status:
        filters.append(Loan.employment_status == employment_status.strip())
    if next_call_date is not None:
        filters.append(Loan.next_call_date == next_call_date)
    if search and search.strip():
        term = f"%{search.strip()}%"
        filters.append(
            or_(
                Loan.customer_name.ilike(term),
                Loan.customer_contact_no.ilike(term),
                Loan.normalized_contact.ilike(term),
                Loan.executive_name.ilike(term),
            )
        )
    return await _list_domain_records(db, Loan, current_user, filters, _serialize_loan, page, limit)


@router.get("/loans/{loan_id}", response_model=LoanResponse, summary="Get single loan lead")
async def get_loan_by_id(
    loan_id: uuid.UUID,
    current_user: User = Depends(require_roles(ALL_CRM_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    return await _get_domain_record(db, Loan, loan_id, current_user, _serialize_loan, "Loan")


# ==============================================================================
# 6. Dynamic Custom Form Type Records (/crm/records/{form_type})
# ==============================================================================

@router.get(
    "/crm/records/{form_type}",
    response_model=DynamicRecordsListResponse,
    summary="List records from a dynamically generated custom_<form_type> table",
)
async def list_custom_form_records(
    form_type: str,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    current_user: User = Depends(require_roles(ALL_CRM_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    return await list_dynamic_records(db, form_type, current_user, page=page, limit=limit)


@router.get(
    "/crm/records/{form_type}/{record_id}",
    summary="Get a single record from a dynamically generated custom_<form_type> table",
)
async def get_custom_form_record(
    form_type: str,
    record_id: uuid.UUID,
    current_user: User = Depends(require_roles(ALL_CRM_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    return await get_dynamic_record(db, form_type, record_id, current_user)
