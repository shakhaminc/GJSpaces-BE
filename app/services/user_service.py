import uuid
from typing import Optional, Tuple
from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.security import get_password_hash, verify_password
from app.models.user import Role, User
from app.schemas.user import RoleNameEnum, UserCreate, UserMeResponse, UserResponse


def serialize_user(user: User) -> UserResponse:
    """Serializes a SQLAlchemy User entity to a clean UserResponse DTO."""
    role_name = user.role.role_name if user.role else "Unknown"
    return UserResponse(
        id=user.id,
        first_name=user.first_name,
        last_name=user.last_name,
        email=user.email,
        contact_number=user.contact_number,
        role_name=role_name,
        status=user.status,
    )


def serialize_user_me(user: User) -> UserMeResponse:
    """Serializes a SQLAlchemy User entity to a clean UserMeResponse DTO containing only profile info."""
    role_name = user.role.role_name if user.role else "Unknown"
    return UserMeResponse(
        role_name=role_name,
        first_name=user.first_name,
        last_name=user.last_name,
        email=user.email,
        contact_number=user.contact_number,
    )


async def find_active_user_by_identifier(
    db: AsyncSession, email_or_contact: str
) -> Optional[User]:
    """Finds a non-deleted user by case-insensitive email or contact number."""
    cleaned = email_or_contact.strip()
    stmt = (
        select(User)
        .where(
            (
                (func.lower(User.email) == cleaned.lower())
                | (User.contact_number == cleaned)
            )
            & (User.is_deleted == False)
        )
        .options(selectinload(User.role))
    )
    result = await db.execute(stmt)
    return result.scalar_one_or_none()


async def authenticate_user_with_reason(
    db: AsyncSession, email_or_contact: str, password: str
) -> Tuple[Optional[User], Optional[str]]:
    """Validates credentials and returns (user, failure_reason) where reason is 'not_found' or 'invalid_password'."""
    user = await find_active_user_by_identifier(db, email_or_contact)
    if not user:
        return None, "not_found"
    if not verify_password(password, user.password):
        return None, "invalid_password"
    return user, None


async def authenticate_user(
    db: AsyncSession, email_or_contact: str, password: str
) -> Optional[User]:
    """Validates user credentials against email or contact number."""
    user, _ = await authenticate_user_with_reason(db, email_or_contact, password)
    return user


async def create_user_with_role(
    db: AsyncSession, user_in: UserCreate
) -> User:
    """Creates a new user and assigns the selected or default role."""
    normalized_email = str(user_in.email).strip().lower()

    # Check duplicate email or contact number among active (non-deleted) users
    dup_stmt = select(User).where(
        (
            (func.lower(User.email) == normalized_email)
            | (User.contact_number == user_in.contact_number)
        )
        & (User.is_deleted == False)
    )
    existing_user = (await db.execute(dup_stmt)).scalar_one_or_none()
    if existing_user:
        if existing_user.email.lower() == normalized_email:
            detail = f"Email '{normalized_email}' is already registered."
        else:
            detail = f"Contact number '{user_in.contact_number}' is already registered."
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)

    # Determine target role (by role_name, role_id, or default to Employee)
    if user_in.role_name:
        role_stmt = select(Role).where(
            (Role.role_name.ilike(user_in.role_name.strip())) & (Role.is_deleted == False)
        )
        role = (await db.execute(role_stmt)).scalar_one_or_none()
        if not role:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Role with name '{user_in.role_name}' does not exist."
            )
    elif user_in.role_id is not None:
        role_stmt = select(Role).where((Role.id == user_in.role_id) & (Role.is_deleted == False))
        role = (await db.execute(role_stmt)).scalar_one_or_none()
        if not role:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Role with ID '{user_in.role_id}' does not exist."
            )
    else:
        # Default to Employee role
        role_stmt = select(Role).where(
            (Role.role_name == RoleNameEnum.EMPLOYEE.value) & (Role.is_deleted == False)
        )
        role = (await db.execute(role_stmt)).scalar_one_or_none()
        if not role:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Default 'Employee' role is not initialized in database."
            )

    # Prevent secondary Super Admin creation via standard endpoint
    if role.role_name.lower() == RoleNameEnum.SUPER_ADMIN.value.lower():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Secondary Super Admin users cannot be created via this endpoint."
        )

    new_user = User(
        id=uuid.uuid4(),
        role_id=role.id,
        first_name=user_in.first_name,
        last_name=user_in.last_name,
        password=get_password_hash(user_in.password),
        email=normalized_email,
        contact_number=user_in.contact_number,
        status=user_in.status or "active",
        is_deleted=False,
    )
    db.add(new_user)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An active user with this email or contact number already exists.",
        )

    # Reload with role relationship
    stmt = select(User).where(User.id == new_user.id).options(selectinload(User.role))
    result = await db.execute(stmt)
    return result.scalar_one()


async def seed_default_roles_and_super_admin(db: AsyncSession) -> None:
    """Initializes master roles (Super Admin, Manager, Employee) and seeds Super Admin from .env."""
    default_roles = [
        RoleNameEnum.SUPER_ADMIN.value,
        RoleNameEnum.MANAGER.value,
        RoleNameEnum.EMPLOYEE.value,
    ]

    for role_name in default_roles:
        stmt = select(Role).where(Role.role_name == role_name)
        role = (await db.execute(stmt)).scalar_one_or_none()
        if not role:
            role = Role(
                role_name=role_name,
                is_deleted=False
            )
            db.add(role)
    await db.commit()

    # Find Super Admin role
    admin_role_stmt = select(Role).where(Role.role_name == RoleNameEnum.SUPER_ADMIN.value)
    admin_role = (await db.execute(admin_role_stmt)).scalar_one()

    # Seed Super Admin User if doesn't exist
    admin_stmt = select(User).where(User.email == settings.ADMIN_EMAIL)
    admin_user = (await db.execute(admin_stmt)).scalar_one_or_none()

    if not admin_user:
        admin_user = User(
            id=uuid.uuid4(),
            role_id=admin_role.id,
            first_name=settings.ADMIN_FIRST_NAME,
            last_name=settings.ADMIN_LAST_NAME,
            password=get_password_hash(settings.ADMIN_PASSWORD),
            email=settings.ADMIN_EMAIL,
            contact_number=settings.ADMIN_CONTACT_NUMBER,
            status="active",
            is_deleted=False,
        )
        db.add(admin_user)
        await db.commit()
