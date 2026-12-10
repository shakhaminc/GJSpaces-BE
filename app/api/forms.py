import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models.user import User
from app.schemas.form import (
    FormCreate,
    FormDetailResponse,
    FormFieldCreate,
    FormFieldReorderRequest,
    FormFieldResponse,
    FormFieldUpdate,
    FormResponse,
    FormTypeCreate,
    FormTypeResponse,
    FormTypeUpdate,
    FormUpdate,
)
from app.schemas.user import RoleNameEnum
from app.services.form_service import (
    add_field_to_form,
    create_form,
    create_form_type,
    delete_field,
    delete_form,
    delete_form_type,
    get_field_by_id,
    get_form_by_id,
    list_fields_by_form_id,
    list_form_types,
    list_forms,
    reorder_fields,
    update_field,
    update_form,
    update_form_type,
)

router = APIRouter(prefix="/forms", tags=["Configurable Forms"])


# ==============================================================================
# Form Type Operations (must precede /{form_id} routes)
# ==============================================================================

@router.get("/types", response_model=List[FormTypeResponse])
async def get_all_form_types(
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    current_user: User = Depends(require_roles([RoleNameEnum.SUPER_ADMIN, RoleNameEnum.MANAGER, RoleNameEnum.EMPLOYEE])),
    db: AsyncSession = Depends(get_db),
):
    """Lists all non-deleted form types (5 core enum types + any custom types)."""
    items = await list_form_types(db, is_active=is_active)
    return [FormTypeResponse.model_validate(ft) for ft in items]


@router.post("/types", response_model=FormTypeResponse, status_code=status.HTTP_201_CREATED)
async def create_new_form_type(
    payload: FormTypeCreate,
    current_user: User = Depends(require_roles([RoleNameEnum.SUPER_ADMIN])),
    db: AsyncSession = Depends(get_db),
):
    """Super Admin endpoint to create a new form type before creating a form of that type."""
    ft = await create_form_type(db, payload)
    return FormTypeResponse.model_validate(ft)


@router.put("/types/{type_id}", response_model=FormTypeResponse)
async def update_existing_form_type(
    type_id: int,
    payload: FormTypeUpdate,
    current_user: User = Depends(require_roles([RoleNameEnum.SUPER_ADMIN])),
    db: AsyncSession = Depends(get_db),
):
    """Super Admin endpoint to update a form type."""
    ft = await update_form_type(db, type_id, payload)
    return FormTypeResponse.model_validate(ft)


@router.delete("/types/{type_id}", status_code=status.HTTP_200_OK)
async def delete_existing_form_type(
    type_id: int,
    current_user: User = Depends(require_roles([RoleNameEnum.SUPER_ADMIN])),
    db: AsyncSession = Depends(get_db),
):
    """Super Admin endpoint to soft-delete a custom form type (blocks core types or types in use)."""
    await delete_form_type(db, type_id)
    return {
        "status": "success",
        "message": f"Form type '{type_id}' has been soft-deleted successfully.",
    }


# ==============================================================================
# Form Operations
# ==============================================================================

@router.post("", response_model=FormResponse, status_code=status.HTTP_201_CREATED)
async def create_new_form(
    form_in: FormCreate,
    current_user: User = Depends(require_roles([RoleNameEnum.SUPER_ADMIN])),
    db: AsyncSession = Depends(get_db),
):
    """Super Admin endpoint to create a new form definition."""
    form = await create_form(db, form_in)
    return FormResponse(
        id=form.id,
        form_type=form.form_type,
        form_title=form.form_title,
        description=form.description,
        is_active=form.is_active,
        field_count=0,
        created_at=form.created_at,
        updated_at=form.updated_at,
    )


@router.get("", response_model=List[FormResponse])
async def get_all_forms(
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    form_type: Optional[str] = Query(None, description="Filter by form_type (e.g. lead_form, loan_form, project_form)"),
    current_user: User = Depends(require_roles([RoleNameEnum.SUPER_ADMIN, RoleNameEnum.MANAGER, RoleNameEnum.EMPLOYEE])),
    db: AsyncSession = Depends(get_db),
):
    """Retrieves all forms with their respective active field counts."""
    forms_data = await list_forms(db, is_active=is_active, form_type=form_type)
    return [FormResponse(**f) for f in forms_data]


@router.get("/", include_in_schema=False)
async def get_form_missing_id(
    current_user: User = Depends(require_roles([RoleNameEnum.SUPER_ADMIN, RoleNameEnum.MANAGER, RoleNameEnum.EMPLOYEE])),
):
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Form ID is required. Please provide a valid form ID in the URL.",
    )


@router.put("", include_in_schema=False)
@router.put("/", include_in_schema=False)
async def update_form_missing_id(
    current_user: User = Depends(require_roles([RoleNameEnum.SUPER_ADMIN])),
):
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Form ID is required in the URL path. Please provide a valid form ID.",
    )


@router.delete("", include_in_schema=False)
@router.delete("/", include_in_schema=False)
async def delete_form_missing_id(
    current_user: User = Depends(require_roles([RoleNameEnum.SUPER_ADMIN])),
):
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Form ID is required. Please provide a valid form ID in the URL.",
    )


@router.get("/{form_id}", response_model=FormDetailResponse)
async def get_form_details(
    form_id: uuid.UUID,
    current_user: User = Depends(require_roles([RoleNameEnum.SUPER_ADMIN, RoleNameEnum.MANAGER, RoleNameEnum.EMPLOYEE])),
    db: AsyncSession = Depends(get_db),
):
    """Retrieves full form structure with all its ordered fields."""
    form = await get_form_by_id(db, form_id)
    fields = [FormFieldResponse.model_validate(fld) for fld in form.fields]
    active_field_count = len([f for f in fields if f.is_active])

    return FormDetailResponse(
        id=form.id,
        form_type=form.form_type,
        form_title=form.form_title,
        description=form.description,
        is_active=form.is_active,
        field_count=active_field_count,
        created_at=form.created_at,
        updated_at=form.updated_at,
        fields=fields,
    )


@router.put("/{form_id}", response_model=FormResponse)
async def update_form_metadata(
    form_id: uuid.UUID,
    form_in: FormUpdate,
    current_user: User = Depends(require_roles([RoleNameEnum.SUPER_ADMIN])),
    db: AsyncSession = Depends(get_db),
):
    """Super Admin endpoint to update form type, title, description, or is_active toggle."""
    form = await update_form(db, form_id, form_in)
    active_field_count = len([fld for fld in form.fields if not fld.is_deleted and fld.is_active])

    return FormResponse(
        id=form.id,
        form_type=form.form_type,
        form_title=form.form_title,
        description=form.description,
        is_active=form.is_active,
        field_count=active_field_count,
        created_at=form.created_at,
        updated_at=form.updated_at,
    )


@router.delete("/{form_id}", status_code=status.HTTP_200_OK)
async def delete_form_endpoint(
    form_id: uuid.UUID,
    current_user: User = Depends(require_roles([RoleNameEnum.SUPER_ADMIN])),
    db: AsyncSession = Depends(get_db),
):
    """Super Admin endpoint to soft-delete a form and its fields."""
    await delete_form(db, form_id)
    return {
        "status": "success",
        "message": f"Form '{form_id}' and all its fields have been soft-deleted successfully.",
    }


# ==============================================================================
# Field Operations
# ==============================================================================

@router.get("/{form_id}/fields", response_model=List[FormFieldResponse])
async def get_form_fields_by_form_id(
    form_id: uuid.UUID,
    is_active: Optional[bool] = Query(None, description="Filter by active status"),
    current_user: User = Depends(require_roles([RoleNameEnum.SUPER_ADMIN, RoleNameEnum.MANAGER, RoleNameEnum.EMPLOYEE])),
    db: AsyncSession = Depends(get_db),
):
    """Retrieves ordered fields for a specific form by form_id."""
    fields = await list_fields_by_form_id(db, form_id, is_active=is_active)
    return [FormFieldResponse.model_validate(f) for f in fields]


@router.get("/fields/{field_id}", response_model=FormFieldResponse)
async def get_single_field_by_id(
    field_id: uuid.UUID,
    current_user: User = Depends(require_roles([RoleNameEnum.SUPER_ADMIN, RoleNameEnum.MANAGER, RoleNameEnum.EMPLOYEE])),
    db: AsyncSession = Depends(get_db),
):
    """Retrieves a single form field by field_id."""
    field = await get_field_by_id(db, field_id)
    return FormFieldResponse.model_validate(field)


@router.post("/{form_id}/fields", response_model=FormFieldResponse, status_code=status.HTTP_201_CREATED)
async def add_new_field(
    form_id: uuid.UUID,
    field_in: FormFieldCreate,
    current_user: User = Depends(require_roles([RoleNameEnum.SUPER_ADMIN])),
    db: AsyncSession = Depends(get_db),
):
    """Super Admin endpoint to add a new field to a form."""
    field = await add_field_to_form(db, form_id, field_in)
    return FormFieldResponse.model_validate(field)


@router.put("/fields/{field_id}", response_model=FormFieldResponse)
async def update_existing_field(
    field_id: uuid.UUID,
    field_in: FormFieldUpdate,
    current_user: User = Depends(require_roles([RoleNameEnum.SUPER_ADMIN])),
    db: AsyncSession = Depends(get_db),
):
    """Super Admin endpoint to update field properties (name, type, options, required, order, active)."""
    field = await update_field(db, field_id, field_in)
    return FormFieldResponse.model_validate(field)


@router.delete("/fields/{field_id}", status_code=status.HTTP_200_OK)
async def delete_existing_field(
    field_id: uuid.UUID,
    current_user: User = Depends(require_roles([RoleNameEnum.SUPER_ADMIN])),
    db: AsyncSession = Depends(get_db),
):
    """Super Admin endpoint to soft-delete a field."""
    await delete_field(db, field_id)
    return {
        "status": "success",
        "message": f"Field '{field_id}' has been soft-deleted successfully.",
    }


@router.put("/{form_id}/reorder-fields", response_model=List[FormFieldResponse])
async def reorder_form_fields(
    form_id: uuid.UUID,
    payload: FormFieldReorderRequest,
    current_user: User = Depends(require_roles([RoleNameEnum.SUPER_ADMIN])),
    db: AsyncSession = Depends(get_db),
):
    """Super Admin endpoint to bulk update display orders for fields within a form."""
    reordered_fields = await reorder_fields(db, form_id, payload.orders)
    return [FormFieldResponse.model_validate(f) for f in reordered_fields]
