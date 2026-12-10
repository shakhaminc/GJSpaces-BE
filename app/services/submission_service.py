import math
import re
import uuid
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from fastapi import HTTPException, status
from sqlalchemy import exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.form import Form, FormField, FormType
from app.models.raw_lead import RawLead
from app.models.submission import FormSubmission, FormSubmissionValue
from app.models.user import User
from app.schemas.form import normalize_form_type_key
from app.schemas.raw_lead import BatchAssignmentStatusEnum
from app.services.domain_sync_service import (
    soft_delete_domain_record_for_submission,
    sync_submission_to_domain,
)
from app.schemas.submission import (
    DuplicateActionEnum,
    DuplicateCheckResponse,
    DuplicateMatchSummary,
    SubmissionCreateRequest,
    SubmissionDetailResponse,
    SubmissionListResponse,
    SubmissionSummaryResponse,
    SubmissionUpdateRequest,
    SubmissionUserSummary,
    SubmissionValueResponse,
)
from app.schemas.user import RoleNameEnum

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# ==============================================================================
# Helper Functions: Normalization, RBAC, Validation, Serialization
# ==============================================================================

def normalize_phone(raw: Optional[str]) -> Optional[str]:
    """Extracts digits and returns canonical 10-digit suffix when length >= 10."""
    if raw is None:
        return None
    digits = "".join(ch for ch in str(raw) if ch.isdigit())
    if not digits:
        return None
    if len(digits) >= 10:
        return digits[-10:]
    return digits


def _is_privileged(user: User) -> bool:
    role_name = user.role.role_name if user.role else ""
    return role_name in (RoleNameEnum.SUPER_ADMIN.value, RoleNameEnum.MANAGER.value)


def _can_access_submission(user: User, submission: FormSubmission) -> bool:
    if _is_privileged(user):
        return True
    return submission.submitted_by == user.id or submission.assigned_to == user.id


def _full_name(user: Optional[User]) -> str:
    if not user:
        return "Unassigned"
    return f"{user.first_name} {user.last_name}".strip() if user.last_name else user.first_name


def _is_empty_value(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, str) and val.strip() == "":
        return True
    if isinstance(val, list) and len(val) == 0:
        return True
    return False


def _allowed_option_values(options: Optional[Any]) -> Optional[List[str]]:
    if not options or not isinstance(options, list):
        return None
    allowed: List[str] = []
    for opt in options:
        if isinstance(opt, dict):
            val = opt.get("value") if opt.get("value") is not None else opt.get("label")
            if val is not None:
                allowed.append(str(val))
        else:
            allowed.append(str(opt))
    return allowed


def _validate_and_normalize_field_value(
    field: FormField, raw_val: Any
) -> Tuple[Any, Optional[str]]:
    """Validates a single submitted value against FormField metadata and returns (value_json, value_text)."""
    if _is_empty_value(raw_val):
        return None, None

    ftype = field.field_type.lower().strip()

    if ftype in ("text", "textarea"):
        if isinstance(raw_val, (dict, list)):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Field '{field.field_name}' expects a text value.",
            )
        text_val = str(raw_val).strip()
        return text_val, text_val

    if ftype == "phone":
        if isinstance(raw_val, (dict, list, bool)):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Field '{field.field_name}' expects a valid phone number string.",
            )
        phone_str = str(raw_val).strip()
        digits = "".join(ch for ch in phone_str if ch.isdigit())
        if len(digits) < 7 or len(digits) > 15:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Field '{field.field_name}' must contain between 7 and 15 digits.",
            )
        return phone_str, phone_str

    if ftype == "email":
        email_str = str(raw_val).strip()
        if not EMAIL_REGEX.match(email_str):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Field '{field.field_name}' must be a valid email address.",
            )
        return email_str, email_str

    if ftype == "number":
        if isinstance(raw_val, bool):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Field '{field.field_name}' expects a numeric value.",
            )
        try:
            num_float = float(raw_val)
        except (TypeError, ValueError):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Field '{field.field_name}' expects a numeric value.",
            )
        num_val: Any = int(num_float) if num_float.is_integer() and not isinstance(raw_val, float) else num_float
        return num_val, str(num_val)

    if ftype == "date":
        if isinstance(raw_val, date) and not isinstance(raw_val, datetime):
            iso = raw_val.isoformat()
            return iso, iso
        if not isinstance(raw_val, str):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Field '{field.field_name}' expects a date in YYYY-MM-DD format.",
            )
        try:
            parsed = date.fromisoformat(raw_val.strip())
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Field '{field.field_name}' must be a valid ISO date (YYYY-MM-DD).",
            )
        iso = parsed.isoformat()
        return iso, iso

    if ftype == "boolean":
        if isinstance(raw_val, bool):
            return raw_val, ("Yes" if raw_val else "No")
        if isinstance(raw_val, str):
            lowered = raw_val.strip().lower()
            if lowered in ("yes", "true", "1"):
                return True, "Yes"
            if lowered in ("no", "false", "0"):
                return False, "No"
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Field '{field.field_name}' expects a boolean (true/false or Yes/No).",
        )

    if ftype == "checkbox":
        allowed = _allowed_option_values(field.options)
        if allowed:
            if not isinstance(raw_val, list):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Field '{field.field_name}' expects a list of selected checkbox options.",
                )
            lookup = {opt.strip().lower(): opt for opt in allowed}
            normalized_items: List[str] = []
            for item in raw_val:
                item_str = str(item).strip()
                if not item_str:
                    continue
                if item_str.lower() not in lookup:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Invalid option '{item_str}' in '{field.field_name}'. Allowed options: {allowed}",
                    )
                normalized_items.append(lookup[item_str.lower()])
            return normalized_items, ", ".join(normalized_items)
        if isinstance(raw_val, bool):
            return raw_val, ("Yes" if raw_val else "No")
        if isinstance(raw_val, str):
            lowered = raw_val.strip().lower()
            if lowered in ("yes", "true", "1"):
                return True, "Yes"
            if lowered in ("no", "false", "0"):
                return False, "No"
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Field '{field.field_name}' expects a boolean (true/false) or option list.",
        )

    if ftype in ("select", "radio"):
        if isinstance(raw_val, (dict, list)):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Field '{field.field_name}' expects a single option value.",
            )
        val_str = str(raw_val).strip()
        allowed = _allowed_option_values(field.options)
        if allowed is not None:
            lookup = {opt.strip().lower(): opt for opt in allowed}
            if val_str.lower() not in lookup:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid option '{val_str}' for field '{field.field_name}'. Allowed options: {allowed}",
                )
            val_str = lookup[val_str.lower()]
        return val_str, val_str

    if ftype == "multiselect":
        if not isinstance(raw_val, list):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Field '{field.field_name}' expects a list of option values.",
            )
        allowed = _allowed_option_values(field.options)
        normalized_items: List[str] = []
        lookup = {opt.strip().lower(): opt for opt in allowed} if allowed is not None else None
        for item in raw_val:
            item_str = str(item).strip()
            if not item_str:
                continue
            if lookup is not None:
                if item_str.lower() not in lookup:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Invalid option '{item_str}' in '{field.field_name}'. Allowed options: {allowed}",
                    )
                item_str = lookup[item_str.lower()]
            normalized_items.append(item_str)
        return normalized_items, ", ".join(normalized_items)

    val_str = str(raw_val).strip()
    return raw_val, val_str


def _extract_summary_metadata(
    active_fields: List[FormField],
    normalized_values: Dict[uuid.UUID, Tuple[Any, Optional[str]]],
) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """Extracts primary_name, primary_contact, and normalized_contact."""
    primary_name: Optional[str] = None
    primary_contact: Optional[str] = None

    priority_name_keys = ("customer name", "project name", "builder name", "name")
    for target_key in priority_name_keys:
        for fld in active_fields:
            if fld.field_name.strip().lower() == target_key:
                _, txt = normalized_values.get(fld.id, (None, None))
                if txt:
                    primary_name = txt[:255]
                    break
        if primary_name:
            break

    if not primary_name:
        excluded = ("fos name", "company name", "preferred bank name")
        for fld in active_fields:
            if fld.field_type.lower() == "text":
                fname_lower = fld.field_name.strip().lower()
                if not any(ex in fname_lower for ex in excluded):
                    _, txt = normalized_values.get(fld.id, (None, None))
                    if txt:
                        primary_name = txt[:255]
                        break

    for fld in active_fields:
        if fld.field_type.lower() == "phone":
            _, txt = normalized_values.get(fld.id, (None, None))
            if txt:
                primary_contact = txt[:50]
                break

    if not primary_contact:
        for fld in active_fields:
            fname_lower = fld.field_name.strip().lower()
            if any(k in fname_lower for k in ("contact", "phone", "mobile")):
                _, txt = normalized_values.get(fld.id, (None, None))
                if txt:
                    primary_contact = txt[:50]
                    break

    return primary_name, primary_contact, normalize_phone(primary_contact)


def _serialize_user_summary(user: Optional[User]) -> Optional[SubmissionUserSummary]:
    if not user:
        return None
    return SubmissionUserSummary(
        id=user.id,
        first_name=user.first_name,
        last_name=user.last_name,
        email=user.email,
    )


def serialize_submission_summary(sub: FormSubmission) -> SubmissionSummaryResponse:
    return SubmissionSummaryResponse(
        id=sub.id,
        form_id=sub.form_id,
        form_title=sub.form.form_title if sub.form else "Unknown Form",
        form_type=sub.form.form_type if sub.form else None,
        primary_name=sub.primary_name,
        primary_contact=sub.primary_contact,
        submitted_by=_serialize_user_summary(sub.submitter),
        assigned_to=_serialize_user_summary(sub.assignee),
        created_at=sub.created_at,
        updated_at=sub.updated_at,
    )


def serialize_submission_detail(
    sub: FormSubmission,
    action_taken: Optional[str] = None,
) -> SubmissionDetailResponse:
    field_order_map: Dict[uuid.UUID, int] = {}
    if sub.form and sub.form.fields:
        field_order_map = {fld.id: fld.display_order for fld in sub.form.fields}

    ordered_values = sorted(
        sub.values,
        key=lambda v: field_order_map.get(v.field_id, v.field.display_order if v.field else 9999),
    )

    value_responses = [
        SubmissionValueResponse(
            id=v.id,
            field_id=v.field_id,
            field_name=v.field_name_snapshot,
            field_type=v.field_type_snapshot,
            value=v.value_json,
            value_text=v.value_text,
            display_order=field_order_map.get(v.field_id, v.field.display_order if v.field else 0),
        )
        for v in ordered_values
    ]

    summary = serialize_submission_summary(sub)
    return SubmissionDetailResponse(
        **summary.model_dump(),
        action_taken=action_taken,
        values=value_responses,
    )


# ==============================================================================
# Validation & Persistence Helpers
# ==============================================================================

async def _get_active_form_with_fields(db: AsyncSession, form_id: uuid.UUID) -> Tuple[Form, List[FormField]]:
    stmt = (
        select(Form)
        .where((Form.id == form_id) & (Form.is_deleted == False))
        .options(selectinload(Form.fields))
    )
    form = (await db.execute(stmt)).scalar_one_or_none()
    if not form:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Form with ID '{form_id}' was not found.",
        )
    if not form.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Form '{form.form_title}' is currently inactive and cannot accept submissions.",
        )

    active_fields = sorted(
        [fld for fld in form.fields if not fld.is_deleted and fld.is_active],
        key=lambda f: f.display_order,
    )
    return form, active_fields


def _validate_submission_payload_values(
    active_fields: List[FormField],
    raw_values: Dict[str, Any],
    require_all_mandatory: bool = True,
) -> Dict[uuid.UUID, Tuple[Any, Optional[str]]]:
    field_map: Dict[uuid.UUID, FormField] = {fld.id: fld for fld in active_fields}
    normalized: Dict[uuid.UUID, Tuple[Any, Optional[str]]] = {}

    for raw_key, raw_val in raw_values.items():
        try:
            fid = uuid.UUID(str(raw_key))
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid field UUID '{raw_key}'.",
            )
        field = field_map.get(fid)
        if not field:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Field '{raw_key}' does not belong to this form or is inactive.",
            )
        normalized[fid] = _validate_and_normalize_field_value(field, raw_val)

    if require_all_mandatory:
        _assert_required_fields_present(active_fields, normalized)

    return normalized


def _assert_required_fields_present(
    active_fields: List[FormField],
    values_map: Dict[uuid.UUID, Tuple[Any, Optional[str]]],
) -> None:
    missing = []
    for fld in active_fields:
        if fld.is_required:
            pair = values_map.get(fld.id)
            if pair is None or _is_empty_value(pair[0]):
                missing.append(fld.field_name)
    if missing:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Missing required field(s): {', '.join(missing)}",
        )


def _upsert_submission_values(
    db: AsyncSession,
    submission_id: uuid.UUID,
    active_fields: List[FormField],
    normalized_values: Dict[uuid.UUID, Tuple[Any, Optional[str]]],
    existing_map: Optional[Dict[uuid.UUID, FormSubmissionValue]] = None,
) -> None:
    """Inserts or updates FormSubmissionValue rows for a submission."""
    existing_map = existing_map or {}
    field_lookup = {fld.id: fld for fld in active_fields}

    for fid, (val_json, val_text) in normalized_values.items():
        fld = field_lookup[fid]
        if fid in existing_map:
            existing_map[fid].field_name_snapshot = fld.field_name
            existing_map[fid].field_type_snapshot = fld.field_type
            existing_map[fid].value_json = val_json
            existing_map[fid].value_text = val_text
        else:
            db.add(
                FormSubmissionValue(
                    id=uuid.uuid4(),
                    submission_id=submission_id,
                    field_id=fid,
                    field_name_snapshot=fld.field_name,
                    field_type_snapshot=fld.field_type,
                    value_json=val_json,
                    value_text=val_text,
                )
            )


async def _load_submission_for_response(db: AsyncSession, submission_id: uuid.UUID) -> FormSubmission:
    stmt = (
        select(FormSubmission)
        .where((FormSubmission.id == submission_id) & (FormSubmission.is_deleted == False))
        .options(
            selectinload(FormSubmission.form).selectinload(Form.fields),
            selectinload(FormSubmission.form).selectinload(Form.form_type_obj),
            selectinload(FormSubmission.submitter),
            selectinload(FormSubmission.assignee),
            selectinload(FormSubmission.values).selectinload(FormSubmissionValue.field),
        )
        .execution_options(populate_existing=True)
    )
    sub = (await db.execute(stmt)).scalar_one_or_none()
    if not sub:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Submission with ID '{submission_id}' was not found.",
        )
    return sub


# ==============================================================================
# Duplicate Phone Lookup
# ==============================================================================

async def find_duplicate_submissions_by_phone(
    db: AsyncSession,
    phone: str,
    current_user: User,
    form_id: Optional[uuid.UUID] = None,
    override_form_id: Optional[uuid.UUID] = None,
) -> DuplicateCheckResponse:
    norm = normalize_phone(phone)
    if not norm or len(norm) < 7:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please provide a valid phone number with at least 7 digits.",
        )

    stmt = (
        select(FormSubmission)
        .where((FormSubmission.normalized_contact == norm) & (FormSubmission.is_deleted == False))
        .options(
            selectinload(FormSubmission.form).selectinload(Form.form_type_obj),
            selectinload(FormSubmission.submitter),
            selectinload(FormSubmission.assignee),
        )
        .order_by(FormSubmission.updated_at.desc())
    )
    if form_id is not None:
        stmt = stmt.where(FormSubmission.form_id == form_id)

    rows = list((await db.execute(stmt)).scalars().all())
    matches = []
    for row in rows:
        same_form_ok = override_form_id is None or row.form_id == override_form_id
        matches.append(
            DuplicateMatchSummary(
                submission_id=row.id,
                form_id=row.form_id,
                form_title=row.form.form_title if row.form else "Unknown Form",
                primary_name=row.primary_name,
                primary_contact=row.primary_contact,
                submitted_by_name=_full_name(row.submitter),
                assigned_to_name=_full_name(row.assignee),
                can_override=_can_access_submission(current_user, row) and same_form_ok,
                created_at=row.created_at,
                updated_at=row.updated_at,
            )
        )

    if matches:
        return DuplicateCheckResponse(
            is_duplicate=True,
            normalized_phone=norm,
            message="Duplicate phone number detected. Choose 'override' to update existing data or 'add_new' to create a new record.",
            prompt_options=["override", "add_new"],
            matches=matches,
        )

    return DuplicateCheckResponse(
        is_duplicate=False,
        normalized_phone=norm,
        message="No existing record found for this phone number.",
        prompt_options=[],
        matches=[],
    )


# ==============================================================================
# Core CRUD Operations
# ==============================================================================

async def _validate_and_prefill_from_raw_lead(
    db: AsyncSession,
    current_user: User,
    raw_lead_id: uuid.UUID,
    active_fields: List[FormField],
    raw_values: Dict[str, Any],
) -> Tuple[RawLead, Dict[str, Any]]:
    stmt = (
        select(RawLead)
        .where((RawLead.id == raw_lead_id) & (RawLead.is_deleted == False))
        .options(selectinload(RawLead.batch))
    )
    raw_lead = (await db.execute(stmt)).scalar_one_or_none()
    if not raw_lead:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Raw lead '{raw_lead_id}' was not found.",
        )
    if not raw_lead.batch or raw_lead.batch.assignment_status != BatchAssignmentStatusEnum.CONFIRMED.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Raw lead batch must be confirmed before converting via form submission.",
        )
    if not _is_privileged(current_user) and raw_lead.assigned_to != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only submit forms for raw leads assigned to you.",
        )
    if raw_lead.status == "converted" or raw_lead.converted_submission_id is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This raw lead has already been converted into a lead.",
        )

    enriched = dict(raw_values)
    for fld in active_fields:
        key_str = str(fld.id)
        if not _is_empty_value(enriched.get(key_str)):
            continue
        fname_lower = fld.field_name.strip().lower()
        if fname_lower in ("customer name", "name") and raw_lead.name:
            enriched[key_str] = raw_lead.name
        elif (fld.field_type.lower() == "phone" or "contact" in fname_lower) and raw_lead.mobile_no:
            enriched[key_str] = raw_lead.mobile_no
    return raw_lead, enriched


async def create_or_override_submission(
    db: AsyncSession,
    current_user: User,
    payload: SubmissionCreateRequest,
) -> Tuple[Optional[SubmissionDetailResponse], Optional[DuplicateCheckResponse]]:
    """
    Validates and saves a dynamic form submission into the database,
    syncs it to its dedicated domain/dynamic table, and optionally converts a raw_lead.
    """
    form, active_fields = await _get_active_form_with_fields(db, payload.form_id)

    raw_lead: Optional[RawLead] = None
    effective_values = payload.values
    if payload.raw_lead_id is not None:
        raw_lead, effective_values = await _validate_and_prefill_from_raw_lead(
            db, current_user, payload.raw_lead_id, active_fields, payload.values
        )

    normalized_values = _validate_submission_payload_values(
        active_fields, effective_values, require_all_mandatory=True
    )

    primary_name, primary_contact, norm_contact = _extract_summary_metadata(
        active_fields, normalized_values
    )

    if norm_contact and len(norm_contact) >= 7:
        dup_check = await find_duplicate_submissions_by_phone(
            db,
            primary_contact,
            current_user=current_user,
            form_id=None,
            override_form_id=form.id,
        )
        if dup_check.is_duplicate and payload.duplicate_action == DuplicateActionEnum.CHECK:
            return None, dup_check

        if payload.duplicate_action == DuplicateActionEnum.OVERRIDE:
            target_sub = await _resolve_override_target(
                db, current_user, dup_check, payload.override_submission_id, form.id
            )
            return await _apply_override(
                db=db,
                target_sub=target_sub,
                active_fields=active_fields,
                normalized_values=normalized_values,
                primary_name=primary_name,
                primary_contact=primary_contact,
                norm_contact=norm_contact,
                raw_lead=raw_lead,
            ), None
    elif payload.duplicate_action == DuplicateActionEnum.OVERRIDE:
        if payload.override_submission_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot use duplicate_action='override' without a phone number or override_submission_id.",
            )
        target_sub = await _load_submission_for_response(db, payload.override_submission_id)
        if not _can_access_submission(current_user, target_sub):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to override this submission.",
            )
        if target_sub.form_id != form.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot override a submission created with a different form.",
            )
        return await _apply_override(
            db=db,
            target_sub=target_sub,
            active_fields=active_fields,
            normalized_values=normalized_values,
            primary_name=primary_name,
            primary_contact=primary_contact,
            norm_contact=norm_contact,
            raw_lead=raw_lead,
        ), None

    submission = FormSubmission(
        id=uuid.uuid4(),
        form_id=form.id,
        submitted_by=current_user.id,
        assigned_to=raw_lead.assigned_to if (raw_lead and raw_lead.assigned_to) else current_user.id,
        primary_name=primary_name,
        primary_contact=primary_contact,
        normalized_contact=norm_contact,
    )
    db.add(submission)
    await db.flush()

    _upsert_submission_values(db, submission.id, active_fields, normalized_values)
    await db.flush()

    loaded_for_sync = await _load_submission_for_response(db, submission.id)
    await sync_submission_to_domain(
        db, loaded_for_sync, raw_lead_id=raw_lead.id if raw_lead else None
    )

    if raw_lead is not None:
        raw_lead.status = "converted"
        raw_lead.converted_submission_id = submission.id

    await db.commit()
    loaded = await _load_submission_for_response(db, submission.id)
    return serialize_submission_detail(loaded, action_taken="created"), None


async def _resolve_override_target(
    db: AsyncSession,
    current_user: User,
    dup_check: DuplicateCheckResponse,
    override_submission_id: Optional[uuid.UUID],
    target_form_id: uuid.UUID,
) -> FormSubmission:
    if override_submission_id is not None:
        target = await _load_submission_for_response(db, override_submission_id)
        if not _can_access_submission(current_user, target):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to override a submission you neither created nor are assigned to.",
            )
        if target.form_id != target_form_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot override a submission created with a different form.",
            )
        return target

    if not dup_check.matches:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No existing submission found with this phone number to override.",
        )

    overridable = [m for m in dup_check.matches if m.can_override]
    if not overridable:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Duplicate record belongs to another user or form. Choose 'add_new' instead of overriding.",
        )
    if len(overridable) > 1:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Multiple overridable submissions match this phone number. "
                "Please specify 'override_submission_id' to choose which record to override."
            ),
        )
    return await _load_submission_for_response(db, overridable[0].submission_id)


async def _apply_override(
    db: AsyncSession,
    target_sub: FormSubmission,
    active_fields: List[FormField],
    normalized_values: Dict[uuid.UUID, Tuple[Any, Optional[str]]],
    primary_name: Optional[str],
    primary_contact: Optional[str],
    norm_contact: Optional[str],
    raw_lead: Optional[RawLead] = None,
) -> SubmissionDetailResponse:
    existing_map = {v.field_id: v for v in target_sub.values}
    _upsert_submission_values(db, target_sub.id, active_fields, normalized_values, existing_map)

    target_sub.primary_name = primary_name
    target_sub.primary_contact = primary_contact
    target_sub.normalized_contact = norm_contact

    await db.flush()
    loaded_for_sync = await _load_submission_for_response(db, target_sub.id)
    await sync_submission_to_domain(
        db, loaded_for_sync, raw_lead_id=raw_lead.id if raw_lead else None
    )

    if raw_lead is not None:
        raw_lead.status = "converted"
        raw_lead.converted_submission_id = target_sub.id

    await db.commit()
    loaded = await _load_submission_for_response(db, target_sub.id)
    return serialize_submission_detail(loaded, action_taken="overridden")


async def list_submissions(
    db: AsyncSession,
    current_user: User,
    form_id: Optional[uuid.UUID] = None,
    form_type: Optional[str] = None,
    search: Optional[str] = None,
    page: int = 1,
    limit: int = 20,
) -> SubmissionListResponse:
    """Lists submissions scoped by role (Employees see only created or assigned records)."""
    base_filters = [FormSubmission.is_deleted == False]

    if not _is_privileged(current_user):
        base_filters.append(
            or_(
                FormSubmission.submitted_by == current_user.id,
                FormSubmission.assigned_to == current_user.id,
            )
        )

    if form_id is not None:
        base_filters.append(FormSubmission.form_id == form_id)
    if form_type is not None and form_type.strip():
        try:
            ft_key = normalize_form_type_key(form_type)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
        base_filters.append(
            exists(
                select(Form.id)
                .join(FormType, Form.form_type_id == FormType.id)
                .where((Form.id == FormSubmission.form_id) & (FormType.form_type == ft_key))
            )
        )

    if search and search.strip():
        term = f"%{search.strip()}%"
        norm_term = normalize_phone(search)
        search_clauses = [
            FormSubmission.primary_name.ilike(term),
            FormSubmission.primary_contact.ilike(term),
            exists(
                select(FormSubmissionValue.id).where(
                    (FormSubmissionValue.submission_id == FormSubmission.id)
                    & (FormSubmissionValue.value_text.ilike(term))
                )
            ),
        ]
        if norm_term:
            search_clauses.append(FormSubmission.normalized_contact.ilike(f"%{norm_term}%"))
        base_filters.append(or_(*search_clauses))

    count_stmt = select(func.count(FormSubmission.id)).where(*base_filters)
    total = (await db.execute(count_stmt)).scalar() or 0

    offset = (page - 1) * limit
    data_stmt = (
        select(FormSubmission)
        .where(*base_filters)
        .options(
            selectinload(FormSubmission.form).selectinload(Form.form_type_obj),
            selectinload(FormSubmission.submitter),
            selectinload(FormSubmission.assignee),
        )
        .order_by(FormSubmission.updated_at.desc())
        .offset(offset)
        .limit(limit)
    )
    rows = list((await db.execute(data_stmt)).scalars().all())
    total_pages = math.ceil(total / limit) if total > 0 else 1

    return SubmissionListResponse(
        items=[serialize_submission_summary(r) for r in rows],
        total=total,
        page=page,
        limit=limit,
        total_pages=total_pages,
    )


async def get_submission_detail(
    db: AsyncSession,
    submission_id: uuid.UUID,
    current_user: User,
) -> SubmissionDetailResponse:
    sub = await _load_submission_for_response(db, submission_id)
    if not _can_access_submission(current_user, sub):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to view this submission.",
        )
    return serialize_submission_detail(sub)


async def update_submission(
    db: AsyncSession,
    submission_id: uuid.UUID,
    current_user: User,
    payload: SubmissionUpdateRequest,
) -> SubmissionDetailResponse:
    """Allows owner/assignee (or Manager/Super Admin) to edit submitted form values."""
    sub = await _load_submission_for_response(db, submission_id)
    if not _can_access_submission(current_user, sub):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to edit this submission.",
        )

    _, active_fields = await _get_active_form_with_fields(db, sub.form_id)
    updated_normalized = _validate_submission_payload_values(
        active_fields, payload.values, require_all_mandatory=False
    )

    existing_map = {v.field_id: v for v in sub.values}
    merged_values: Dict[uuid.UUID, Tuple[Any, Optional[str]]] = {
        fid: (v.value_json, v.value_text) for fid, v in existing_map.items()
    }
    merged_values.update(updated_normalized)
    _assert_required_fields_present(active_fields, merged_values)

    _upsert_submission_values(db, sub.id, active_fields, updated_normalized, existing_map)

    primary_name, primary_contact, norm_contact = _extract_summary_metadata(
        active_fields, merged_values
    )
    sub.primary_name = primary_name
    sub.primary_contact = primary_contact
    sub.normalized_contact = norm_contact

    await db.flush()
    loaded_for_sync = await _load_submission_for_response(db, sub.id)
    await sync_submission_to_domain(db, loaded_for_sync)

    await db.commit()
    loaded = await _load_submission_for_response(db, sub.id)
    return serialize_submission_detail(loaded, action_taken="updated")


async def soft_delete_submission(
    db: AsyncSession,
    submission_id: uuid.UUID,
) -> bool:
    stmt = (
        select(FormSubmission)
        .where((FormSubmission.id == submission_id) & (FormSubmission.is_deleted == False))
        .options(selectinload(FormSubmission.form).selectinload(Form.form_type_obj))
    )
    sub = (await db.execute(stmt)).scalar_one_or_none()
    if not sub:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Submission with ID '{submission_id}' was not found.",
        )
    sub.is_deleted = True
    sub.deleted_at = datetime.now(timezone.utc)
    await soft_delete_domain_record_for_submission(db, sub)
    await db.commit()
    return True
