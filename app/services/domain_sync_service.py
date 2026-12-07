import re
import uuid
from datetime import date, datetime, timezone
from typing import Any, Dict, Optional, Tuple, Type
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.crm_entities import (
    CommercialProject,
    Lead,
    Loan,
    Plotting,
    Project,
)
from app.models.form import Form
from app.models.lead_config import LeadStatus
from app.models.submission import FormSubmission, FormSubmissionValue
from app.schemas.form import FormTypeEnum
from app.services.dynamic_table_service import (
    is_custom_form_type,
    soft_delete_dynamic_submission_row,
    upsert_dynamic_submission_row,
)


def _norm_field_key(name: str) -> str:
    """Normalizes field labels for resilient mapping (handles trailing dots/extra spaces)."""
    cleaned = re.sub(r"[^a-z0-9]+", " ", name.strip().lower())
    return re.sub(r"\s+", " ", cleaned).strip()


# Normalized Field Label -> Domain Model Column Name
LEAD_FIELD_MAP: Dict[str, str] = {
    "customer name": "customer_name",
    "lead source": "lead_source_text",
    "customer contact no": "customer_contact_no",
    "configuration": "configuration",
    "preferred location": "preferred_location",
    "tentative budget": "tentative_budget",
    "how much funding is ready": "funding_ready",
    "carpet area": "carpet_area",
    "living in own house or rented": "residence_type",
    "since how long you are staying in current area months year": "current_stay_duration",
    "possession timeline": "possession_timeline",
    "purchasing purpose": "purchasing_purpose",
    "occupation": "occupation",
    "company name": "company_name",
    "company location": "company_location",
    "designation": "designation",
    "married": "married",
    "kids": "kids",
    "school details": "school_details",
    "want to take a loan": "want_loan",
    "tentitive loan amount required": "tentative_loan_amount",
    "tentative loan amount required": "tentative_loan_amount",
    "preferred bank name for loan": "preferred_bank_name",
    "family income in lakh": "family_income",
    "which company car you are using": "car_company",
    "next call date": "next_call_date",
    "comment": "comment",
}

PROJECT_FIELD_MAP: Dict[str, str] = {
    "fos name": "fos_name",
    "project name": "project_name",
    "builder name": "builder_name",
    "rera number": "rera_number",
    "preferred location": "preferred_location",
    "sub location": "sub_location",
    "total land parcel": "total_land_parcel",
    "total wings": "total_wings",
    "total wings launched": "total_wings_launched",
    "total stories": "total_stories",
    "flats per floor": "flats_per_floor",
    "total units": "total_units",
    "2 bhk carpet area": "carpet_area_2bhk",
    "3 bhk carpet area": "carpet_area_3bhk",
    "4 bhk carpet area": "carpet_area_4bhk",
    "other carpet area": "carpet_area_other",
    "2 bhk costing": "costing_2bhk",
    "3 bhk costing": "costing_3bhk",
    "4 bhk costing": "costing_4bhk",
    "other costing": "costing_other",
    "amenities": "amenities",
    "unique selling points": "unique_selling_points",
    "other projects of same builder": "other_builder_projects",
    "rera possession builder commitment": "rera_possession_commitment",
    "project marketed by": "project_marketed_by",
    "sourcing manager name number": "sourcing_manager_contact",
    "site head name number": "site_head_contact",
    "cp payout starting in percentage": "cp_payout_percent",
    "tagging period in days months": "tagging_period",
}

PLOTTING_FIELD_MAP: Dict[str, str] = {
    "fos name": "fos_name",
    "plotting type": "plotting_type",
    "preferred location": "preferred_location",
    "total no of plots": "total_plots",
    "min plot sizes": "min_plot_size",
    "max plot size": "max_plot_size",
    "min costing": "min_costing",
    "max costing": "max_costing",
    "how much fsi per plot": "fsi_per_plot",
    "possession": "possession",
    "builder any other projects": "other_builder_projects",
    "is investor deal available": "investor_deal_available",
}

COMMERCIAL_FIELD_MAP: Dict[str, str] = {
    "fos name": "fos_name",
    "project name": "project_name",
    "builder name": "builder_name",
    "commercial type": "commercial_type",
    "preferred location": "preferred_location",
    "location landmark": "location_landmark",
    "min carpet area of office": "min_carpet_office",
    "max carpet area of office": "max_carpet_office",
    "min carpet area of shop": "min_carpet_shop",
    "max carpet area of shops": "max_carpet_shop",
    "min carpet of studio": "min_carpet_studio",
    "max carpet of studio": "max_carpet_studio",
    "min cost of office": "min_cost_office",
    "max cost of office": "max_cost_office",
    "min cost of shop": "min_cost_shop",
    "max cost of shop": "max_cost_shop",
    "min cost of studio": "min_cost_studio",
    "max cost of studio": "max_cost_studio",
    "possession": "possession",
    "tentitive roi": "tentative_roi",
    "tentative roi": "tentative_roi",
    "any investor deal available": "investor_deal_available",
}

LOAN_FIELD_MAP: Dict[str, str] = {
    "lead source": "lead_source",
    "executive name": "executive_name",
    "customer name": "customer_name",
    "customer contact no": "customer_contact_no",
    "employment status": "employment_status",
    "loan type": "loan_type",
    "tentative loan amount required": "tentative_loan_amount",
    "next call date": "next_call_date",
    "comment": "comment",
}

CORE_TYPE_TO_MODEL_AND_MAP: Dict[str, Tuple[Type[Any], Dict[str, str]]] = {
    FormTypeEnum.LEAD_FORM.value: (Lead, LEAD_FIELD_MAP),
    FormTypeEnum.PROJECT_FORM.value: (Project, PROJECT_FIELD_MAP),
    FormTypeEnum.PLOTTING_FORM.value: (Plotting, PLOTTING_FIELD_MAP),
    FormTypeEnum.COMMERCIAL_PROJECT_FORM.value: (CommercialProject, COMMERCIAL_FIELD_MAP),
    FormTypeEnum.LOAN_FORM.value: (Loan, LOAN_FIELD_MAP),
}

INT_COLUMNS = {
    "total_wings", "total_wings_launched", "total_stories",
    "flats_per_floor", "total_units", "total_plots",
}
DATE_COLUMNS = {"next_call_date"}
BOOL_COLUMNS = {"want_loan"}


def _coerce_column_value(col_name: str, val_json: Any, val_text: Optional[str]) -> Any:
    if val_json is None and (val_text is None or val_text == ""):
        return None
    if col_name in BOOL_COLUMNS:
        return bool(val_json)
    if col_name in INT_COLUMNS:
        try:
            return int(float(val_json))
        except (TypeError, ValueError):
            return None
    if col_name in DATE_COLUMNS:
        if isinstance(val_json, date) and not isinstance(val_json, datetime):
            return val_json
        if isinstance(val_json, str):
            try:
                return date.fromisoformat(val_json)
            except ValueError:
                return None
        return None
    return val_text if val_text is not None else str(val_json)


async def _get_default_new_lead_status_id(db: AsyncSession) -> Optional[int]:
    stmt = select(LeadStatus.id).where(
        (func.lower(LeadStatus.name) == "new lead")
        & (LeadStatus.is_deleted == False)
        & (LeadStatus.is_active == True)
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def sync_submission_to_domain(
    db: AsyncSession,
    submission: FormSubmission,
    raw_lead_id: Optional[uuid.UUID] = None,
) -> Optional[uuid.UUID]:
    """
    Syncs a FormSubmission into its dedicated core table (leads/projects/plottings/commercial_projects/loans)
    or its dynamically created custom_<form_type> table.
    """
    form = submission.form
    if not form or not form.form_type:
        return None

    form_type_key = form.form_type
    if is_custom_form_type(form_type_key):
        await upsert_dynamic_submission_row(db, form, submission)
        return None

    entry = CORE_TYPE_TO_MODEL_AND_MAP.get(form_type_key)
    if not entry:
        return None

    model_cls, field_map = entry

    mapped_attrs: Dict[str, Any] = {}
    extra_fields: Dict[str, Any] = {}

    for val_row in submission.values:
        norm_label = _norm_field_key(val_row.field_name_snapshot)
        col_name = field_map.get(norm_label)
        if col_name:
            mapped_attrs[col_name] = _coerce_column_value(
                col_name, val_row.value_json, val_row.value_text
            )
        else:
            if val_row.value_json is not None:
                extra_fields[val_row.field_name_snapshot] = val_row.value_json

    # Fallback required summary values for core tables
    if model_cls in (Lead, Loan):
        mapped_attrs.setdefault("customer_name", submission.primary_name or "Unknown")
        mapped_attrs.setdefault("customer_contact_no", submission.primary_contact or "")
        mapped_attrs["normalized_contact"] = submission.normalized_contact or ""
        if raw_lead_id is not None:
            mapped_attrs["raw_lead_id"] = raw_lead_id
    elif model_cls is Project:
        mapped_attrs.setdefault("project_name", submission.primary_name or "Untitled Project")

    existing_stmt = select(model_cls).where(model_cls.submission_id == submission.id)
    record = (await db.execute(existing_stmt)).scalar_one_or_none()

    if record:
        record.form_id = submission.form_id
        record.assigned_to = submission.assigned_to
        record.is_deleted = False
        record.deleted_at = None
        record.extra_fields = extra_fields or None
        for k, v in mapped_attrs.items():
            setattr(record, k, v)
    else:
        init_kwargs: Dict[str, Any] = {
            "id": uuid.uuid4(),
            "submission_id": submission.id,
            "form_id": submission.form_id,
            "submitted_by": submission.submitted_by,
            "assigned_to": submission.assigned_to,
            "extra_fields": extra_fields or None,
            **mapped_attrs,
        }
        if model_cls is Lead and "lead_status_id" not in init_kwargs:
            init_kwargs["lead_status_id"] = await _get_default_new_lead_status_id(db)
        record = model_cls(**init_kwargs)
        db.add(record)

    await db.flush()
    return record.id


async def soft_delete_domain_record_for_submission(
    db: AsyncSession, submission: FormSubmission
) -> None:
    if not submission.form or not submission.form.form_type:
        return
    form_type_key = submission.form.form_type

    if is_custom_form_type(form_type_key):
        await soft_delete_dynamic_submission_row(db, form_type_key, submission.id)
        return

    entry = CORE_TYPE_TO_MODEL_AND_MAP.get(form_type_key)
    if not entry:
        return
    model_cls, _ = entry
    stmt = select(model_cls).where(
        (model_cls.submission_id == submission.id) & (model_cls.is_deleted == False)
    )
    record = (await db.execute(stmt)).scalar_one_or_none()
    if record:
        record.is_deleted = True
        record.deleted_at = datetime.now(timezone.utc)


async def backfill_existing_submissions(db: AsyncSession) -> None:
    """Idempotently ensures all existing non-deleted FormSubmissions are synced into their domain tables."""
    stmt = (
        select(FormSubmission)
        .where(FormSubmission.is_deleted == False)
        .options(
            selectinload(FormSubmission.form).selectinload(Form.form_type_obj),
            selectinload(FormSubmission.values).selectinload(FormSubmissionValue.field),
        )
    )
    submissions = list((await db.execute(stmt)).scalars().all())
    for sub in submissions:
        await sync_submission_to_domain(db, sub)
    await db.commit()
