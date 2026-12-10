import hashlib
import logging
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from fastapi import HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.security import get_password_hash
from app.models.otp import PasswordResetToken, UserOTP
from app.models.user import User
from app.services.email_service import send_login_otp_email


OTP_EXPIRY_MINUTES = 10
PASSWORD_RESET_EXPIRY_MINUTES = 15

logger = logging.getLogger(__name__)
_uvicorn_logger = logging.getLogger("uvicorn.error")


def _log_generated_otp(email: str, purpose: str, otp_code: str, expire_minutes: int) -> None:
    """Logs generated OTP so developers/operators can see it in server logs."""
    msg = f"[OTP] purpose={purpose} email={email} otp={otp_code} expires_in_minutes={expire_minutes}"
    if _uvicorn_logger.handlers:
        _uvicorn_logger.info(msg)
    elif logger.hasHandlers():
        logger.info(msg)
    else:
        print(msg, flush=True)


def generate_six_digit_otp() -> str:
    """Generates a random 6-digit numeric OTP."""
    return f"{secrets.randbelow(900000) + 100000}"


async def generate_and_save_login_otp(
    db: AsyncSession,
    user: User,
) -> tuple[str, str]:
    """Invalidates older active OTPs, generates a fresh 6-digit OTP, and saves it in database."""
    now = datetime.now(timezone.utc)

    # Invalidate previous unused login OTPs for this user
    await db.execute(
        update(UserOTP)
        .where(
            (UserOTP.user_id == user.id)
            & (UserOTP.purpose == "login")
            & (UserOTP.is_used == False)
        )
        .values(is_used=True)
    )

    otp_code = generate_six_digit_otp()
    expires_at = now + timedelta(minutes=OTP_EXPIRY_MINUTES)

    otp_record = UserOTP(
        id=uuid.uuid4(),
        user_id=user.id,
        otp_code=otp_code,
        purpose="login",
        expires_at=expires_at,
        is_used=False,
    )
    db.add(otp_record)
    await db.commit()

    _log_generated_otp(
        email=user.email,
        purpose="login",
        otp_code=otp_code,
        expire_minutes=OTP_EXPIRY_MINUTES,
    )

    recipient_name = f"{user.first_name} {user.last_name or ''}".strip()
    return otp_code, recipient_name


async def generate_and_send_login_otp(
    db: AsyncSession,
    user: User,
) -> str:
    """Backward compatible: generates, commits, and sends OTP email immediately."""
    otp_code, recipient_name = await generate_and_save_login_otp(db, user)
    await send_login_otp_email(
        to_email=user.email,
        recipient_name=recipient_name,
        otp_code=otp_code,
        expire_minutes=OTP_EXPIRY_MINUTES,
    )
    return otp_code


async def verify_login_otp(
    db: AsyncSession,
    email: str,
    otp_code: str,
) -> User:
    """Verifies that the provided OTP is valid, unused, and unexpired for the user."""
    # Find active user (case-insensitive email or contact number)
    cleaned_identifier = email.strip()
    stmt = (
        select(User)
        .where(
            (
                (func.lower(User.email) == cleaned_identifier.lower())
                | (User.contact_number == cleaned_identifier)
            )
            & (User.is_deleted == False)
        )
        .options(selectinload(User.role))
    )
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"User with identifier '{email}' was not found."
        )

    if user.status != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is inactive. Please contact Super Admin."
        )

    now = datetime.now(timezone.utc)

    # Find matching unexpired, unused OTP
    otp_stmt = (
        select(UserOTP)
        .where(
            (UserOTP.user_id == user.id)
            & (UserOTP.otp_code == otp_code.strip())
            & (UserOTP.purpose == "login")
            & (UserOTP.is_used == False)
            & (UserOTP.expires_at > now)
        )
        .order_by(UserOTP.created_at.desc())
    )
    otp_result = await db.execute(otp_stmt)
    otp_record = otp_result.scalar_one_or_none()

    if not otp_record:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired OTP. Please check the code or request a new one."
        )

    # Mark OTP as used
    otp_record.is_used = True
    await db.commit()

    return user


def _hash_reset_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _log_password_reset(email: str, raw_token: str, reset_link: str, expire_minutes: int) -> None:
    msg = (
        f"[RESET_PASSWORD] email={email} token={raw_token} "
        f"reset_link={reset_link} expires_in_minutes={expire_minutes}"
    )
    if _uvicorn_logger.handlers:
        _uvicorn_logger.info(msg)
    elif logger.hasHandlers():
        logger.info(msg)
    else:
        print(msg, flush=True)


async def create_password_reset_token(
    db: AsyncSession,
    email: str,
) -> tuple[User, str, str]:
    """Generates a single-use password reset token, invalidates older unused ones, and builds reset link."""
    cleaned_email = email.strip().lower()
    stmt = select(User).where(
        (func.lower(User.email) == cleaned_email) & (User.is_deleted == False)
    )
    user = (await db.execute(stmt)).scalar_one_or_none()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Email address is not registered. Please register first.",
        )
    if user.status != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is inactive. Please contact Super Admin.",
        )

    now = datetime.now(timezone.utc)
    await db.execute(
        update(PasswordResetToken)
        .where(
            (PasswordResetToken.user_id == user.id)
            & (PasswordResetToken.is_used == False)
        )
        .values(is_used=True)
    )

    raw_token = secrets.token_urlsafe(32)
    token_record = PasswordResetToken(
        id=uuid.uuid4(),
        user_id=user.id,
        token_hash=_hash_reset_token(raw_token),
        expires_at=now + timedelta(minutes=PASSWORD_RESET_EXPIRY_MINUTES),
        is_used=False,
    )
    db.add(token_record)
    await db.commit()

    base_frontend = (settings.FRONTEND_URL or settings.BASE_URL).rstrip("/")
    reset_link = f"{base_frontend}/reset-password?token={raw_token}"
    recipient_name = f"{user.first_name} {user.last_name or ''}".strip()

    _log_password_reset(
        email=user.email,
        raw_token=raw_token,
        reset_link=reset_link,
        expire_minutes=PASSWORD_RESET_EXPIRY_MINUTES,
    )
    return user, recipient_name, reset_link


async def validate_password_reset_token(
    db: AsyncSession,
    raw_token: str,
) -> PasswordResetToken:
    """Validates that a password reset token exists, is unused, unexpired, and belongs to an active user."""
    token_hash = _hash_reset_token(raw_token.strip())
    now = datetime.now(timezone.utc)
    stmt = (
        select(PasswordResetToken)
        .where(
            (PasswordResetToken.token_hash == token_hash)
            & (PasswordResetToken.is_used == False)
            & (PasswordResetToken.expires_at > now)
        )
        .options(selectinload(PasswordResetToken.user))
    )
    token_record = (await db.execute(stmt)).scalar_one_or_none()
    if not token_record or not token_record.user or token_record.user.is_deleted:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired password reset token.",
        )
    if token_record.user.status != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is inactive. Please contact Super Admin.",
        )
    return token_record


async def reset_password_with_token(
    db: AsyncSession,
    raw_token: str,
    new_password: str,
) -> User:
    """Resets user's password using a valid reset token and invalidates the token."""
    token_record = await validate_password_reset_token(db, raw_token)
    user = token_record.user
    user.password = get_password_hash(new_password)
    token_record.is_used = True
    await db.commit()
    return user
