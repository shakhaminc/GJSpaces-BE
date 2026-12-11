import json
import math
import re
import uuid
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from fastapi import HTTPException, status
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.crm_entities import DynamicTableColumn
from app.models.form import Form, FormField, FormType
from app.models.submission import FormSubmission
from app.models.user import User
from app.schemas.form import FormTypeEnum, normalize_form_type_key
from app.schemas.user import RoleNameEnum

CORE_FORM_TYPES = {e.value for e in FormTypeEnum}
SAFE_IDENTIFIER_RE = re.compile(r"^[a-z][a-z0-9_]{0,62}$")

FIELD_TYPE_TO_SQL: Dict[str, str] = {
    "text": "TEXT",
    "textarea": "TEXT",
    "phone": "TEXT",
    "email": "TEXT",
    "select": "TEXT",
    "radio": "TEXT",
    "number": "DOUBLE PRECISION",
    "date": "DATE",
    "boolean": "BOOLEAN",
    "multiselect": "JSONB",
    "checkbox": "JSONB",
}


def is_custom_form_type(form_type_key: Optional[str]) -> bool:
    return bool(form_type_key and form_type_key not in CORE_FORM_TYPES)


def get_dynamic_table_name(form_type_key: str) -> str:
    norm = normalize_form_type_key(form_type_key)
    table_name = f"custom_{norm}"[:63].rstrip("_")
    if not SAFE_IDENTIFIER_RE.match(table_name):
        raise ValueError(f"Unsafe dynamic table identifier: {table_name}")
    return table_name


def _quote_ident(ident: str) -> str:
    if not SAFE_IDENTIFIER_RE.match(ident):
        raise ValueError(f"Unsafe SQL identifier: {ident}")
    return f'"{ident}"'


def _sanitize_column_base(field_name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", field_name.strip().lower()).strip("_")
    if not slug:
        slug = "field"
    return f"fld_{slug}"[:55].rstrip("_")


def _coerce_bind_value(sql_type: str, val_json: Any, val_text: Optional[str]) -> Any:
    if val_json is None and (val_text is None or val_text == ""):
        return None
    if sql_type == "JSONB":
        return json.dumps(val_json)
    if sql_type == "DATE":
        if isinstance(val_json, date) and not isinstance(val_json, datetime):
            return val_json
        if isinstance(val_json, str):
            return date.fromisoformat(val_json)
        return None
    if sql_type == "BOOLEAN":
        return bool(val_json)
    if sql_type == "DOUBLE PRECISION":
        return float(val_json)
    # TEXT
    if val_text is not None:
        return val_text
    return str(val_json)


def _serialize_dynamic_row(row_mapping: Any) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for k, v in dict(row_mapping).items():
        if isinstance(v, uuid.UUID):
            out[k] = str(v)
        elif isinstance(v, (datetime, date)):
            out[k] = v.isoformat()
        else:
            out[k] = v
    return out


async def ensure_dynamic_table_for_form_type(db: AsyncSession, form_type_key: str) -> Optional[str]:
    """Creates custom_<form_type> PostgreSQL table if form_type_key is custom."""
    if not is_custom_form_type(form_type_key):
        return None

    table_name = get_dynamic_table_name(form_type_key)
    qt = _quote_ident(table_name)

    await db.execute(
        text(
            f"""
            CREATE TABLE IF NOT EXISTS {qt} (
                id UUID PRIMARY KEY,
                submission_id UUID NOT NULL UNIQUE REFERENCES form_submissions(id) ON DELETE CASCADE,
                form_id UUID NOT NULL REFERENCES forms(id) ON DELETE RESTRICT,
                submitted_by UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
                assigned_to UUID REFERENCES users(id) ON DELETE SET NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                is_deleted BOOLEAN NOT NULL DEFAULT false,
                deleted_at TIMESTAMPTZ
            )
            """
        )
    )
    await db.execute(
        text(f'CREATE INDEX IF NOT EXISTS {_quote_ident(f"ix_{table_name}_sub"[:63])} ON {qt} (submission_id)')
    )
    await db.execute(
        text(f'CREATE INDEX IF NOT EXISTS {_quote_ident(f"ix_{table_name}_owner"[:63])} ON {qt} (submitted_by, assigned_to)')
    )
    return table_name


async def ensure_dynamic_column_for_field(
    db: AsyncSession,
    form_type_obj: Optional[FormType],
    field: FormField,
) -> Optional[DynamicTableColumn]:
    """Ensures a PostgreSQL column exists on custom_<form_type> for a FormField."""
    if not form_type_obj or not is_custom_form_type(form_type_obj.form_type):
        return None

    existing_stmt = select(DynamicTableColumn).where(DynamicTableColumn.field_id == field.id)
    existing = (await db.execute(existing_stmt)).scalar_one_or_none()
    if existing:
        return existing

    table_name = await ensure_dynamic_table_for_form_type(db, form_type_obj.form_type)
    if not table_name:
        return None

    # Deduplicate column name within table
    used_stmt = select(DynamicTableColumn.column_name).where(
        DynamicTableColumn.table_name == table_name
    )
    used_cols = set((await db.execute(used_stmt)).scalars().all())

    base_col = _sanitize_column_base(field.field_name)
    col_name = base_col
    suffix = 2
    while col_name in used_cols:
        col_name = f"{base_col[:50]}_{suffix}"
        suffix += 1

    sql_type = FIELD_TYPE_TO_SQL.get(field.field_type.lower().strip(), "TEXT")
    qt = _quote_ident(table_name)
    qc = _quote_ident(col_name)

    await db.execute(text(f"ALTER TABLE {qt} ADD COLUMN IF NOT EXISTS {qc} {sql_type}"))

    mapping = DynamicTableColumn(
        id=uuid.uuid4(),
        form_type_id=form_type_obj.id,
        field_id=field.id,
        table_name=table_name,
        column_name=col_name,
        sql_type=sql_type,
    )
    db.add(mapping)
    await db.flush()
    return mapping


async def upsert_dynamic_submission_row(
    db: AsyncSession,
    form: Form,
    submission: FormSubmission,
) -> None:
    """Inserts or updates a submission row in the custom_<form_type> table."""
    if not form.form_type_obj or not is_custom_form_type(form.form_type_obj.form_type):
        return

    table_name = await ensure_dynamic_table_for_form_type(db, form.form_type_obj.form_type)
    if not table_name:
        return

    # Ensure every submitted field has a mapped column
    col_mappings: Dict[uuid.UUID, DynamicTableColumn] = {}
    for val_row in submission.values:
        if val_row.field is not None:
            col_map = await ensure_dynamic_column_for_field(db, form.form_type_obj, val_row.field)
            if col_map:
                col_mappings[val_row.field_id] = col_map

    now = datetime.now(timezone.utc)
    col_names: List[str] = [
        "id", "submission_id", "form_id", "submitted_by", "assigned_to",
        "created_at", "updated_at", "is_deleted", "deleted_at",
    ]
    placeholders: List[str] = [
        ":p_id", ":p_submission_id", ":p_form_id", ":p_submitted_by", ":p_assigned_to",
        ":p_created_at", ":p_updated_at", ":p_is_deleted", ":p_deleted_at",
    ]
    params: Dict[str, Any] = {
        "p_id": uuid.uuid4(),
        "p_submission_id": submission.id,
        "p_form_id": submission.form_id,
        "p_submitted_by": submission.submitted_by,
        "p_assigned_to": submission.assigned_to,
        "p_created_at": submission.created_at or now,
        "p_updated_at": now,
        "p_is_deleted": False,
        "p_deleted_at": None,
    }
    update_clauses: List[str] = [
        '"updated_at" = :p_updated_at',
        '"assigned_to" = :p_assigned_to',
        '"is_deleted" = :p_is_deleted',
        '"deleted_at" = :p_deleted_at',
    ]

    for idx, val_row in enumerate(submission.values):
        mapping = col_mappings.get(val_row.field_id)
        if not mapping:
            continue
        param_key = f"dyn_{idx}"
        col_ident = _quote_ident(mapping.column_name)
        col_names.append(mapping.column_name)
        if mapping.sql_type == "JSONB":
            placeholders.append(f"CAST(:{param_key} AS JSONB)")
            update_clauses.append(f"{col_ident} = CAST(:{param_key} AS JSONB)")
        else:
            placeholders.append(f":{param_key}")
            update_clauses.append(f"{col_ident} = :{param_key}")
        params[param_key] = _coerce_bind_value(mapping.sql_type, val_row.value_json, val_row.value_text)

    qt = _quote_ident(table_name)
    quoted_cols = ", ".join(_quote_ident(c) for c in col_names)
    values_sql = ", ".join(placeholders)
    updates_sql = ", ".join(update_clauses)

    await db.execute(
        text(
            f"""
            INSERT INTO {qt} ({quoted_cols})
            VALUES ({values_sql})
            ON CONFLICT (submission_id) DO UPDATE SET {updates_sql}
            """
        ),
        params,
    )


async def soft_delete_dynamic_submission_row(
    db: AsyncSession, form_type_key: str, submission_id: uuid.UUID
) -> None:
    if not is_custom_form_type(form_type_key):
        return
    table_name = get_dynamic_table_name(form_type_key)
    exists_res = (
        await db.execute(
            text("SELECT to_regclass(:tname)"),
            {"tname": table_name},
        )
    ).scalar()
    if not exists_res:
        return

    qt = _quote_ident(table_name)
    await db.execute(
        text(
            f"UPDATE {qt} SET is_deleted = true, deleted_at = :dt, updated_at = :dt "
            f"WHERE submission_id = :sid"
        ),
        {"dt": datetime.now(timezone.utc), "sid": submission_id},
    )


async def _get_custom_form_type_or_404(db: AsyncSession, form_type_key: str) -> Tuple[FormType, str]:
    try:
        norm = normalize_form_type_key(form_type_key)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

    if not is_custom_form_type(norm):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"'{norm}' is a core form type. Use its dedicated endpoint (e.g. /leads, /projects, /plottings, /commercial-projects, /loans).",
        )

    stmt = select(FormType).where((FormType.form_type == norm) & (FormType.is_deleted == False))
    ft = (await db.execute(stmt)).scalar_one_or_none()
    if not ft:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Form type '{norm}' was not found.",
        )

    table_name = get_dynamic_table_name(norm)
    reg = (await db.execute(text("SELECT to_regclass(:tname)"), {"tname": table_name})).scalar()
    if not reg:
        table_name = await ensure_dynamic_table_for_form_type(db, norm) or table_name
        await db.commit()
    return ft, table_name


async def list_dynamic_records(
    db: AsyncSession,
    form_type_key: str,
    current_user: User,
    page: int = 1,
    limit: int = 20,
) -> Dict[str, Any]:
    ft, table_name = await _get_custom_form_type_or_404(db, form_type_key)
    qt = _quote_ident(table_name)

    where_clauses = ["is_deleted = false"]
    params: Dict[str, Any] = {"limit": limit, "offset": (page - 1) * limit}

    role_name = current_user.role.role_name if current_user.role else ""
    if role_name not in (RoleNameEnum.SUPER_ADMIN.value, RoleNameEnum.MANAGER.value):
        where_clauses.append("(submitted_by = :uid OR assigned_to = :uid)")
        params["uid"] = current_user.id

    where_sql = " AND ".join(where_clauses)
    total = (await db.execute(text(f"SELECT COUNT(*) FROM {qt} WHERE {where_sql}"), params)).scalar() or 0
    rows = (
        await db.execute(
            text(f"SELECT * FROM {qt} WHERE {where_sql} ORDER BY updated_at DESC LIMIT :limit OFFSET :offset"),
            params,
        )
    ).mappings().all()

    total_pages = math.ceil(total / limit) if total > 0 else 1
    return {
        "form_type": ft.form_type,
        "table_name": table_name,
        "items": [_serialize_dynamic_row(r) for r in rows],
        "total": total,
        "page": page,
        "limit": limit,
        "total_pages": total_pages,
    }


async def get_dynamic_record(
    db: AsyncSession,
    form_type_key: str,
    record_id: uuid.UUID,
    current_user: User,
) -> Dict[str, Any]:
    _, table_name = await _get_custom_form_type_or_404(db, form_type_key)
    qt = _quote_ident(table_name)

    row = (
        await db.execute(
            text(f"SELECT * FROM {qt} WHERE id = :rid AND is_deleted = false"),
            {"rid": record_id},
        )
    ).mappings().first()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Record '{record_id}' was not found in '{table_name}'.",
        )

    role_name = current_user.role.role_name if current_user.role else ""
    if role_name not in (RoleNameEnum.SUPER_ADMIN.value, RoleNameEnum.MANAGER.value):
        if row["submitted_by"] != current_user.id and row["assigned_to"] != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to view this record.",
            )

    return _serialize_dynamic_row(row)
