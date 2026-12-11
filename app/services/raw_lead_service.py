import csv
import io
import math
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from fastapi import HTTPException, UploadFile, status
from openpyxl import load_workbook
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.raw_lead import RawLead, RawLeadBatch
from app.models.user import Role, User
from app.schemas.raw_lead import (
    AssignmentModeEnum,
    BatchAssignmentStatusEnum,
    DuplicatePolicyEnum,
    EmployeeAssignmentCount,
    RawLeadAssignmentOverride,
    RawLeadBatchAssignmentsUpdateRequest,
    RawLeadBatchConfirmRequest,
    RawLeadBatchResponse,
    RawLeadBatchReviewResponse,
    RawLeadBulkAssignRequest,
    RawLeadImportResponse,
    RawLeadListResponse,
    RawLeadResponse,
    RawLeadRowIssue,
    RawLeadStatusUpdateRequest,
    RawLeadUserSummary,
)
from app.schemas.user import RoleNameEnum
from app.services.submission_service import normalize_phone

MAX_CSV_BYTES = 10 * 1024 * 1024  # 10 MB

NAME_HEADER_ALIASES = {"name", "customer name", "lead name", "full name", "client name"}
ADDRESS_HEADER_ALIASES = {"address", "location", "area", "city", "full address"}
MOBILE_HEADER_ALIASES = {
    "mobile no", "mobile", "mobile number", "phone", "phone no",
    "phone number", "contact", "contact no", "contact number", "mobile_no",
}


# ==============================================================================
# Helpers: Formatting, CSV Parsing, Validation, Serialization
# ==============================================================================

def _is_privileged(user: User) -> bool:
    role_name = user.role.role_name if user.role else ""
    return role_name in (RoleNameEnum.SUPER_ADMIN.value, RoleNameEnum.MANAGER.value)


def _full_name(user: Optional[User]) -> str:
    if not user:
        return "Unassigned"
    return f"{user.first_name} {user.last_name}".strip() if user.last_name else user.first_name


def _serialize_user(user: Optional[User]) -> Optional[RawLeadUserSummary]:
    if not user:
        return None
    return RawLeadUserSummary(
        id=user.id,
        first_name=user.first_name,
        last_name=user.last_name,
        email=user.email,
    )


def _cell_to_text(val: Any) -> Optional[str]:
    """Converts CSV/Excel cell values cleanly to trimmed text (avoids '.0' on Excel integer floats)."""
    if val is None:
        return None
    if isinstance(val, bool):
        return str(val)
    if isinstance(val, int):
        return str(val)
    if isinstance(val, float):
        if val.is_integer():
            return str(int(val))
        return str(val)
    cleaned = re.sub(r"\s+", " ", str(val)).strip()
    return cleaned if cleaned else None


def _clean_text(val: Any) -> Optional[str]:
    return _cell_to_text(val)


def _clean_address(val: Any) -> Optional[str]:
    cleaned = _cell_to_text(val)
    if not cleaned:
        return None
    cleaned = re.sub(r",\s*,+", ",", cleaned)
    cleaned = re.sub(r"(?:,\s*)+$", "", cleaned)
    cleaned = re.sub(r"^(?:,\s*)+", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned if cleaned else None


def _decode_csv_bytes(raw_bytes: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw_bytes.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Unable to decode CSV file. Please upload a valid UTF-8 or Windows-1252 CSV.",
    )


def _extract_tabular_rows(
    filename: str, raw_bytes: bytes
) -> Tuple[List[Optional[str]], List[Tuple[int, Dict[str, Any]]]]:
    """Extracts (headers, [(row_number, row_dict), ...]) from either .csv or .xlsx bytes."""
    lower_name = filename.lower()
    if lower_name.endswith(".csv"):
        text_content = _decode_csv_bytes(raw_bytes)
        reader = csv.DictReader(io.StringIO(text_content))
        rows = [(idx, row) for idx, row in enumerate(reader, start=2)]
        return list(reader.fieldnames or []), rows

    if lower_name.endswith(".xlsx"):
        try:
            wb = load_workbook(io.BytesIO(raw_bytes), read_only=True, data_only=True)
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid or corrupted .xlsx Excel file.",
            )
        try:
            ws = wb.active
            if ws is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Excel workbook contains no active worksheet.",
                )

            headers: List[Optional[str]] = []
            header_row_found = False
            rows: List[Tuple[int, Dict[str, Any]]] = []

            for row_idx, raw_row in enumerate(ws.iter_rows(values_only=True), start=1):
                if not raw_row or all(v is None or str(v).strip() == "" for v in raw_row):
                    continue
                if not header_row_found:
                    headers = [_cell_to_text(cell) for cell in raw_row]
                    header_row_found = True
                    continue

                row_dict: Dict[str, Any] = {}
                for col_idx, header in enumerate(headers):
                    if header:
                        row_dict[header] = raw_row[col_idx] if col_idx < len(raw_row) else None
                rows.append((row_idx, row_dict))

            return headers, rows
        finally:
            wb.close()

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Only .csv and .xlsx files are supported.",
    )


def _resolve_csv_headers(fieldnames: Optional[List[str]]) -> Tuple[str, Optional[str], str, List[str]]:
    """Maps CSV header names to (name_col, address_col, mobile_col, extra_cols)."""
    if not fieldnames:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CSV file is missing a header row.",
        )

    cleaned_headers = [(h, h.strip().lower()) for h in fieldnames if h is not None]
    name_col: Optional[str] = None
    address_col: Optional[str] = None
    mobile_col: Optional[str] = None
    extra_cols: List[str] = []

    for orig, norm in cleaned_headers:
        if norm in NAME_HEADER_ALIASES and name_col is None:
            name_col = orig
        elif norm in ADDRESS_HEADER_ALIASES and address_col is None:
            address_col = orig
        elif norm in MOBILE_HEADER_ALIASES and mobile_col is None:
            mobile_col = orig
        elif orig.strip():
            extra_cols.append(orig)

    if not name_col or not mobile_col:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "CSV must contain Name and Mobile columns (e.g. 'NAME', 'ADDRESS', 'MOBILE NO'). "
                f"Found headers: {[h for h in fieldnames if h]}"
            ),
        )

    return name_col, address_col, mobile_col, extra_cols


def serialize_raw_lead(lead: RawLead) -> RawLeadResponse:
    return RawLeadResponse(
        id=lead.id,
        batch_id=lead.batch_id,
        batch_file_name=lead.batch.file_name if lead.batch else "",
        batch_assignment_status=lead.batch.assignment_status if lead.batch else "pending_review",
        name=lead.name,
        address=lead.address,
        mobile_no=lead.mobile_no,
        normalized_mobile=lead.normalized_mobile,
        extra_data=lead.extra_data,
        status=lead.status,
        remarks=lead.remarks,
        assigned_to=_serialize_user(lead.assignee),
        assigned_by=_serialize_user(lead.assigner),
        assigned_at=lead.assigned_at,
        converted_submission_id=lead.converted_submission_id,
        created_at=lead.created_at,
        updated_at=lead.updated_at,
    )


def serialize_batch(batch: RawLeadBatch) -> RawLeadBatchResponse:
    return RawLeadBatchResponse(
        id=batch.id,
        file_name=batch.file_name,
        source_label=batch.source_label,
        assignment_status=batch.assignment_status,
        total_rows=batch.total_rows,
        imported_count=batch.imported_count,
        duplicate_skipped_count=batch.duplicate_skipped_count,
        failed_count=batch.failed_count,
        uploaded_by=_serialize_user(batch.uploader),
        confirmed_by=_serialize_user(batch.confirmer),
        confirmed_at=batch.confirmed_at,
        created_at=batch.created_at,
        updated_at=batch.updated_at,
    )


# ==============================================================================
# Employee Resolution & Assignment Distribution Helpers
# ==============================================================================

async def _validate_employee_users(db: AsyncSession, employee_ids: List[uuid.UUID]) -> List[User]:
    """Validates that every UUID belongs to an active, non-deleted Employee."""
    unique_ids: List[uuid.UUID] = []
    seen = set()
    for uid in employee_ids:
        if uid not in seen:
            seen.add(uid)
            unique_ids.append(uid)

    stmt = (
        select(User)
        .join(Role, User.role_id == Role.id)
        .where(
            (User.id.in_(unique_ids))
            & (User.is_deleted == False)
            & (User.status == "active")
            & (Role.role_name == RoleNameEnum.EMPLOYEE.value)
        )
        .options(selectinload(User.role))
    )
    rows = list((await db.execute(stmt)).scalars().all())
    found_map = {u.id: u for u in rows}

    missing_or_invalid = [str(uid) for uid in unique_ids if uid not in found_map]
    if missing_or_invalid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid or inactive Employee ID(s): {', '.join(missing_or_invalid)}",
        )

    return [found_map[uid] for uid in unique_ids]


async def _get_all_active_employees(db: AsyncSession) -> List[User]:
    stmt = (
        select(User)
        .join(Role, User.role_id == Role.id)
        .where(
            (User.is_deleted == False)
            & (User.status == "active")
            & (Role.role_name == RoleNameEnum.EMPLOYEE.value)
        )
        .options(selectinload(User.role))
        .order_by(User.first_name.asc(), User.last_name.asc())
    )
    return list((await db.execute(stmt)).scalars().all())


async def _resolve_target_employees(
    db: AsyncSession,
    assignment_mode: AssignmentModeEnum,
    assigned_to: Optional[uuid.UUID],
    employee_ids: Optional[List[uuid.UUID]],
) -> List[User]:
    if assignment_mode == AssignmentModeEnum.UNASSIGNED:
        return []

    if assignment_mode == AssignmentModeEnum.SINGLE:
        if not assigned_to:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="'assigned_to' is required when assignment_mode is 'single'.",
            )
        return await _validate_employee_users(db, [assigned_to])

    # ROUND_ROBIN
    if employee_ids:
        return await _validate_employee_users(db, employee_ids)

    employees = await _get_all_active_employees(db)
    if not employees:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active employees available in the system for round-robin assignment.",
        )
    return employees


def _assign_leads_by_mode(
    leads: List[RawLead],
    mode: AssignmentModeEnum,
    target_employees: List[User],
    actor_id: uuid.UUID,
    now: datetime,
) -> None:
    if mode == AssignmentModeEnum.UNASSIGNED:
        for lead in leads:
            lead.assigned_to = None
            lead.assigned_by = None
            lead.assigned_at = None
        return

    if mode == AssignmentModeEnum.SINGLE:
        emp_id = target_employees[0].id
        for lead in leads:
            lead.assigned_to = emp_id
            lead.assigned_by = actor_id
            lead.assigned_at = now
        return

    # ROUND_ROBIN
    count = len(target_employees)
    for idx, lead in enumerate(leads):
        lead.assigned_to = target_employees[idx % count].id
        lead.assigned_by = actor_id
        lead.assigned_at = now


async def _apply_explicit_overrides(
    db: AsyncSession,
    batch_id: uuid.UUID,
    overrides: List[RawLeadAssignmentOverride],
    actor_id: uuid.UUID,
    now: datetime,
) -> None:
    if not overrides:
        return

    emp_ids = [o.assigned_to for o in overrides if o.assigned_to is not None]
    if emp_ids:
        await _validate_employee_users(db, emp_ids)

    lead_ids = [o.lead_id for o in overrides]
    stmt = select(RawLead).where(
        (RawLead.id.in_(lead_ids))
        & (RawLead.batch_id == batch_id)
        & (RawLead.is_deleted == False)
    )
    leads_map = {lead.id: lead for lead in (await db.execute(stmt)).scalars().all()}

    missing_leads = [str(lid) for lid in lead_ids if lid not in leads_map]
    if missing_leads:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Lead(s) not found in batch '{batch_id}': {', '.join(missing_leads)}",
        )

    for ov in overrides:
        lead = leads_map[ov.lead_id]
        if ov.assigned_to is None:
            lead.assigned_to = None
            lead.assigned_by = None
            lead.assigned_at = None
        else:
            lead.assigned_to = ov.assigned_to
            lead.assigned_by = actor_id
            lead.assigned_at = now


async def _compute_batch_breakdown(
    db: AsyncSession, batch_id: uuid.UUID
) -> Tuple[List[EmployeeAssignmentCount], int]:
    stmt = (
        select(RawLead.assigned_to, func.count(RawLead.id))
        .where((RawLead.batch_id == batch_id) & (RawLead.is_deleted == False))
        .group_by(RawLead.assigned_to)
    )
    rows = (await db.execute(stmt)).all()

    emp_counts: Dict[uuid.UUID, int] = {}
    unassigned_count = 0
    for emp_id, cnt in rows:
        if emp_id is None:
            unassigned_count = cnt
        else:
            emp_counts[emp_id] = cnt

    if not emp_counts:
        return [], unassigned_count

    users_stmt = select(User).where(User.id.in_(list(emp_counts.keys())))
    users_map = {u.id: u for u in (await db.execute(users_stmt)).scalars().all()}

    breakdown = [
        EmployeeAssignmentCount(
            employee_id=emp_id,
            employee_name=_full_name(users_map.get(emp_id)),
            email=users_map[emp_id].email if emp_id in users_map else "",
            assigned_count=cnt,
        )
        for emp_id, cnt in emp_counts.items()
    ]
    breakdown.sort(key=lambda x: (-x.assigned_count, x.employee_name))
    return breakdown, unassigned_count


async def _get_batch_or_404(db: AsyncSession, batch_id: uuid.UUID) -> RawLeadBatch:
    stmt = (
        select(RawLeadBatch)
        .where(RawLeadBatch.id == batch_id)
        .options(selectinload(RawLeadBatch.uploader), selectinload(RawLeadBatch.confirmer))
        .execution_options(populate_existing=True)
    )
    batch = (await db.execute(stmt)).scalar_one_or_none()
    if not batch:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Raw lead batch '{batch_id}' was not found.",
        )
    return batch


# ==============================================================================
# Step 1: CSV Import (Creates Batch in pending_review)
# ==============================================================================

async def import_raw_leads_csv(
    db: AsyncSession,
    current_user: User,
    file: UploadFile,
    source_label: Optional[str],
    assignment_mode: AssignmentModeEnum,
    assigned_to: Optional[uuid.UUID],
    employee_ids: Optional[List[uuid.UUID]],
    duplicate_policy: DuplicatePolicyEnum,
) -> RawLeadImportResponse:
    filename = file.filename or "upload.csv"
    if not filename.lower().endswith((".csv", ".xlsx")):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only .csv and .xlsx files are supported.",
        )

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )
    if len(raw_bytes) > MAX_CSV_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file exceeds maximum allowed size of 10 MB.",
        )

    target_employees = await _resolve_target_employees(
        db, assignment_mode, assigned_to, employee_ids
    )

    headers, extracted_rows = _extract_tabular_rows(filename, raw_bytes)
    name_col, address_col, mobile_col, extra_cols = _resolve_csv_headers(headers)

    parsed_candidates: List[Dict[str, Any]] = []
    errors: List[RawLeadRowIssue] = []
    skipped_duplicates: List[RawLeadRowIssue] = []
    total_rows = 0

    for row_idx, row in extracted_rows:
        # Skip completely blank lines
        if not row or all((v is None or str(v).strip() == "") for v in row.values()):
            continue

        total_rows += 1
        name_val = _clean_text(row.get(name_col))
        mobile_raw = _clean_text(row.get(mobile_col))
        address_val = _clean_address(row.get(address_col)) if address_col else None

        if not name_val:
            errors.append(RawLeadRowIssue(
                row_number=row_idx,
                name=None,
                mobile_no=mobile_raw,
                reason="Missing name",
            ))
            continue

        if not mobile_raw:
            errors.append(RawLeadRowIssue(
                row_number=row_idx,
                name=name_val,
                mobile_no=None,
                reason="Missing mobile number",
            ))
            continue

        digits_only = "".join(ch for ch in mobile_raw if ch.isdigit())
        if len(digits_only) < 7 or len(digits_only) > 15:
            errors.append(RawLeadRowIssue(
                row_number=row_idx,
                name=name_val,
                mobile_no=mobile_raw,
                reason="Invalid mobile number (must contain 7 to 15 digits)",
            ))
            continue

        norm_mobile = normalize_phone(mobile_raw) or digits_only
        extra_data = {}
        for col in extra_cols:
            val = _clean_text(row.get(col))
            if val is not None:
                extra_data[col.strip()] = val

        parsed_candidates.append({
            "row_number": row_idx,
            "name": name_val[:255],
            "address": address_val,
            "mobile_no": mobile_raw[:50],
            "normalized_mobile": norm_mobile[:30],
            "extra_data": extra_data or None,
        })

    if total_rows == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CSV file contains headers but no data rows.",
        )

    # Filter intra-CSV & existing DB duplicates when duplicate_policy == SKIP
    existing_db_mobiles = set()
    if duplicate_policy == DuplicatePolicyEnum.SKIP and parsed_candidates:
        all_norms = list({item["normalized_mobile"] for item in parsed_candidates})
        existing_stmt = select(RawLead.normalized_mobile).where(
            (RawLead.normalized_mobile.in_(all_norms)) & (RawLead.is_deleted == False)
        )
        existing_db_mobiles = set((await db.execute(existing_stmt)).scalars().all())

    seen_in_csv = set()
    leads_to_insert: List[RawLead] = []
    now = datetime.now(timezone.utc)

    batch = RawLeadBatch(
        id=uuid.uuid4(),
        file_name=filename[:255],
        source_label=_clean_text(source_label)[:100] if source_label else None,
        uploaded_by=current_user.id,
        assignment_status=BatchAssignmentStatusEnum.PENDING_REVIEW.value,
        total_rows=total_rows,
    )
    db.add(batch)
    await db.flush()

    for item in parsed_candidates:
        norm = item["normalized_mobile"]
        if duplicate_policy == DuplicatePolicyEnum.SKIP:
            if norm in seen_in_csv:
                skipped_duplicates.append(RawLeadRowIssue(
                    row_number=item["row_number"],
                    name=item["name"],
                    mobile_no=item["mobile_no"],
                    reason="Duplicate mobile number in CSV",
                ))
                continue
            if norm in existing_db_mobiles:
                skipped_duplicates.append(RawLeadRowIssue(
                    row_number=item["row_number"],
                    name=item["name"],
                    mobile_no=item["mobile_no"],
                    reason="Mobile number already exists in raw leads",
                ))
                continue
            seen_in_csv.add(norm)

        leads_to_insert.append(
            RawLead(
                id=uuid.uuid4(),
                batch_id=batch.id,
                name=item["name"],
                address=item["address"],
                mobile_no=item["mobile_no"],
                normalized_mobile=norm,
                extra_data=item["extra_data"],
                status="new",
            )
        )

    _assign_leads_by_mode(leads_to_insert, assignment_mode, target_employees, current_user.id, now)
    db.add_all(leads_to_insert)

    batch.imported_count = len(leads_to_insert)
    batch.duplicate_skipped_count = len(skipped_duplicates)
    batch.failed_count = len(errors)

    await db.commit()

    breakdown, unassigned_count = await _compute_batch_breakdown(db, batch.id)
    return RawLeadImportResponse(
        batch_id=batch.id,
        file_name=batch.file_name,
        source_label=batch.source_label,
        assignment_status=batch.assignment_status,
        total_rows=batch.total_rows,
        imported_count=batch.imported_count,
        duplicate_skipped_count=batch.duplicate_skipped_count,
        failed_count=batch.failed_count,
        assignment_breakdown=breakdown,
        unassigned_count=unassigned_count,
        skipped_duplicates=skipped_duplicates,
        errors=errors,
    )


# ==============================================================================
# Step 2 & 3: Batch Listing, Assignment Review, Adjustment, Confirmation
# ==============================================================================

async def list_batches(
    db: AsyncSession,
    assignment_status: Optional[BatchAssignmentStatusEnum] = None,
) -> List[RawLeadBatchResponse]:
    stmt = (
        select(RawLeadBatch)
        .options(selectinload(RawLeadBatch.uploader), selectinload(RawLeadBatch.confirmer))
        .order_by(RawLeadBatch.created_at.desc())
    )
    if assignment_status is not None:
        stmt = stmt.where(RawLeadBatch.assignment_status == assignment_status.value)
    batches = list((await db.execute(stmt)).scalars().all())
    return [serialize_batch(b) for b in batches]


async def get_batch_review(
    db: AsyncSession,
    batch_id: uuid.UUID,
    assigned_to: Optional[uuid.UUID] = None,
    unassigned: Optional[bool] = None,
    search: Optional[str] = None,
    page: int = 1,
    limit: int = 20,
) -> RawLeadBatchReviewResponse:
    batch = await _get_batch_or_404(db, batch_id)
    breakdown, unassigned_count = await _compute_batch_breakdown(db, batch.id)

    filters = [(RawLead.batch_id == batch.id) & (RawLead.is_deleted == False)]
    if unassigned is True:
        filters.append(RawLead.assigned_to.is_(None))
    elif assigned_to is not None:
        filters.append(RawLead.assigned_to == assigned_to)

    if search and search.strip():
        term = f"%{search.strip()}%"
        norm_term = normalize_phone(search)
        clauses = [
            RawLead.name.ilike(term),
            RawLead.mobile_no.ilike(term),
            RawLead.address.ilike(term),
        ]
        if norm_term:
            clauses.append(RawLead.normalized_mobile.ilike(f"%{norm_term}%"))
        filters.append(or_(*clauses))

    total = (await db.execute(select(func.count(RawLead.id)).where(*filters))).scalar() or 0
    offset = (page - 1) * limit
    leads_stmt = (
        select(RawLead)
        .where(*filters)
        .options(
            selectinload(RawLead.batch),
            selectinload(RawLead.assignee),
            selectinload(RawLead.assigner),
        )
        .order_by(RawLead.created_at.asc(), RawLead.name.asc())
        .offset(offset)
        .limit(limit)
    )
    leads = list((await db.execute(leads_stmt)).scalars().all())
    total_pages = math.ceil(total / limit) if total > 0 else 1

    return RawLeadBatchReviewResponse(
        batch_id=batch.id,
        file_name=batch.file_name,
        source_label=batch.source_label,
        assignment_status=batch.assignment_status,
        total_rows=batch.total_rows,
        imported_count=batch.imported_count,
        duplicate_skipped_count=batch.duplicate_skipped_count,
        failed_count=batch.failed_count,
        assignment_breakdown=breakdown,
        unassigned_count=unassigned_count,
        confirmed_by=_serialize_user(batch.confirmer),
        confirmed_at=batch.confirmed_at,
        created_at=batch.created_at,
        items=[serialize_raw_lead(l) for l in leads],
        total=total,
        page=page,
        limit=limit,
        total_pages=total_pages,
    )


async def update_batch_assignments(
    db: AsyncSession,
    batch_id: uuid.UUID,
    current_user: User,
    payload: RawLeadBatchAssignmentsUpdateRequest,
) -> RawLeadBatchReviewResponse:
    await _get_batch_or_404(db, batch_id)
    now = datetime.now(timezone.utc)
    has_action = False

    # 1. Re-distribute batch (or unassigned rows) if recalculate_mode is set
    if payload.recalculate_mode is not None:
        has_action = True
        target_employees = await _resolve_target_employees(
            db, payload.recalculate_mode, payload.assigned_to, payload.employee_ids
        )
        stmt = select(RawLead).where(
            (RawLead.batch_id == batch_id) & (RawLead.is_deleted == False)
        )
        if payload.only_unassigned:
            stmt = stmt.where(RawLead.assigned_to.is_(None))
        stmt = stmt.order_by(RawLead.created_at.asc(), RawLead.name.asc())
        leads = list((await db.execute(stmt)).scalars().all())
        _assign_leads_by_mode(leads, payload.recalculate_mode, target_employees, current_user.id, now)

    # 2. Transfer leads from one employee to another (or unassign) within this batch
    if payload.transfer_from_employee_id is not None:
        has_action = True
        if payload.transfer_to_employee_id is not None:
            await _validate_employee_users(db, [payload.transfer_to_employee_id])
        stmt = select(RawLead).where(
            (RawLead.batch_id == batch_id)
            & (RawLead.assigned_to == payload.transfer_from_employee_id)
            & (RawLead.is_deleted == False)
        )
        transfer_leads = list((await db.execute(stmt)).scalars().all())
        for lead in transfer_leads:
            if payload.transfer_to_employee_id is None:
                lead.assigned_to = None
                lead.assigned_by = None
                lead.assigned_at = None
            else:
                lead.assigned_to = payload.transfer_to_employee_id
                lead.assigned_by = current_user.id
                lead.assigned_at = now

    # 3. Apply explicit per-lead overrides
    if payload.overrides:
        has_action = True
        await _apply_explicit_overrides(db, batch_id, payload.overrides, current_user.id, now)

    if not has_action:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide at least one assignment change: 'overrides', 'transfer_from_employee_id', or 'recalculate_mode'.",
        )

    await db.commit()
    return await get_batch_review(db, batch_id)


async def confirm_batch_assignments(
    db: AsyncSession,
    batch_id: uuid.UUID,
    current_user: User,
    payload: Optional[RawLeadBatchConfirmRequest] = None,
) -> RawLeadBatchReviewResponse:
    batch = await _get_batch_or_404(db, batch_id)
    if batch.assignment_status == BatchAssignmentStatusEnum.CONFIRMED.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Batch assignments are already confirmed. Use PATCH /raw-leads/assign for post-confirmation reassignments.",
        )

    now = datetime.now(timezone.utc)
    if payload and payload.overrides:
        await _apply_explicit_overrides(db, batch_id, payload.overrides, current_user.id, now)

    # Stamp assigned_at on assigned leads at confirmation time
    leads_stmt = select(RawLead).where(
        (RawLead.batch_id == batch_id)
        & (RawLead.is_deleted == False)
        & (RawLead.assigned_to.is_not(None))
    )
    for lead in (await db.execute(leads_stmt)).scalars().all():
        if lead.assigned_at is None:
            lead.assigned_at = now
        if lead.assigned_by is None:
            lead.assigned_by = current_user.id

    batch.assignment_status = BatchAssignmentStatusEnum.CONFIRMED.value
    batch.confirmed_by = current_user.id
    batch.confirmed_at = now

    await db.commit()
    return await get_batch_review(db, batch_id)


# ==============================================================================
# Lead Queries, Bulk Reassignment, Calling Status & Soft Delete
# ==============================================================================

async def list_raw_leads(
    db: AsyncSession,
    current_user: User,
    batch_id: Optional[uuid.UUID] = None,
    assigned_to: Optional[uuid.UUID] = None,
    unassigned: Optional[bool] = None,
    lead_status: Optional[str] = None,
    assignment_status: Optional[BatchAssignmentStatusEnum] = None,
    search: Optional[str] = None,
    page: int = 1,
    limit: int = 20,
) -> RawLeadListResponse:
    filters = [RawLead.is_deleted == False]

    if not _is_privileged(current_user):
        filters.append(RawLead.assigned_to == current_user.id)
        filters.append(RawLeadBatch.assignment_status == BatchAssignmentStatusEnum.CONFIRMED.value)
    else:
        if unassigned is True:
            filters.append(RawLead.assigned_to.is_(None))
        elif assigned_to is not None:
            filters.append(RawLead.assigned_to == assigned_to)
        if assignment_status is not None:
            filters.append(RawLeadBatch.assignment_status == assignment_status.value)

    if batch_id is not None:
        filters.append(RawLead.batch_id == batch_id)
    if lead_status is not None:
        filters.append(RawLead.status == lead_status.strip().lower())

    if search and search.strip():
        term = f"%{search.strip()}%"
        norm_term = normalize_phone(search)
        clauses = [
            RawLead.name.ilike(term),
            RawLead.mobile_no.ilike(term),
            RawLead.address.ilike(term),
        ]
        if norm_term:
            clauses.append(RawLead.normalized_mobile.ilike(f"%{norm_term}%"))
        filters.append(or_(*clauses))

    count_stmt = (
        select(func.count(RawLead.id))
        .join(RawLeadBatch, RawLead.batch_id == RawLeadBatch.id)
        .where(*filters)
    )
    total = (await db.execute(count_stmt)).scalar() or 0

    offset = (page - 1) * limit
    data_stmt = (
        select(RawLead)
        .join(RawLeadBatch, RawLead.batch_id == RawLeadBatch.id)
        .where(*filters)
        .options(
            selectinload(RawLead.batch),
            selectinload(RawLead.assignee),
            selectinload(RawLead.assigner),
        )
        .order_by(RawLead.updated_at.desc())
        .offset(offset)
        .limit(limit)
    )
    rows = list((await db.execute(data_stmt)).scalars().all())
    total_pages = math.ceil(total / limit) if total > 0 else 1

    return RawLeadListResponse(
        items=[serialize_raw_lead(r) for r in rows],
        total=total,
        page=page,
        limit=limit,
        total_pages=total_pages,
    )


async def _load_raw_lead(db: AsyncSession, lead_id: uuid.UUID) -> RawLead:
    stmt = (
        select(RawLead)
        .where((RawLead.id == lead_id) & (RawLead.is_deleted == False))
        .options(
            selectinload(RawLead.batch),
            selectinload(RawLead.assignee),
            selectinload(RawLead.assigner),
        )
        .execution_options(populate_existing=True)
    )
    lead = (await db.execute(stmt)).scalar_one_or_none()
    if not lead:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Raw lead '{lead_id}' was not found.",
        )
    return lead


def _assert_can_access_lead(user: User, lead: RawLead) -> None:
    if _is_privileged(user):
        return
    is_confirmed = lead.batch and lead.batch.assignment_status == BatchAssignmentStatusEnum.CONFIRMED.value
    if not is_confirmed or lead.assigned_to != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this raw lead.",
        )


async def get_raw_lead_detail(
    db: AsyncSession, lead_id: uuid.UUID, current_user: User
) -> RawLeadResponse:
    lead = await _load_raw_lead(db, lead_id)
    _assert_can_access_lead(current_user, lead)
    return serialize_raw_lead(lead)


async def bulk_assign_raw_leads(
    db: AsyncSession,
    current_user: User,
    payload: RawLeadBulkAssignRequest,
) -> Dict[str, Any]:
    if not payload.lead_ids and not payload.batch_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide either 'lead_ids' or 'batch_id'.",
        )

    target_employees = await _resolve_target_employees(
        db, payload.assignment_mode, payload.assigned_to, payload.employee_ids
    )

    stmt = select(RawLead).where(RawLead.is_deleted == False)
    if payload.lead_ids:
        stmt = stmt.where(RawLead.id.in_(payload.lead_ids))
    else:
        await _get_batch_or_404(db, payload.batch_id)
        stmt = stmt.where(RawLead.batch_id == payload.batch_id)
        if payload.only_unassigned:
            stmt = stmt.where(RawLead.assigned_to.is_(None))

    stmt = stmt.order_by(RawLead.created_at.asc(), RawLead.name.asc())
    leads = list((await db.execute(stmt)).scalars().all())
    if not leads:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No matching raw leads found to assign.",
        )

    now = datetime.now(timezone.utc)
    _assign_leads_by_mode(leads, payload.assignment_mode, target_employees, current_user.id, now)
    await db.commit()

    return {
        "status": "success",
        "updated_count": len(leads),
        "assignment_mode": payload.assignment_mode.value,
    }


async def update_raw_lead_status(
    db: AsyncSession,
    lead_id: uuid.UUID,
    current_user: User,
    payload: RawLeadStatusUpdateRequest,
) -> RawLeadResponse:
    lead = await _load_raw_lead(db, lead_id)
    _assert_can_access_lead(current_user, lead)

    lead.status = payload.status.value
    if payload.remarks is not None:
        lead.remarks = payload.remarks.strip() or None

    await db.commit()
    loaded = await _load_raw_lead(db, lead.id)
    return serialize_raw_lead(loaded)


async def soft_delete_raw_lead(db: AsyncSession, lead_id: uuid.UUID) -> bool:
    lead = await _load_raw_lead(db, lead_id)
    lead.is_deleted = True
    lead.deleted_at = datetime.now(timezone.utc)
    await db.commit()
    return True
