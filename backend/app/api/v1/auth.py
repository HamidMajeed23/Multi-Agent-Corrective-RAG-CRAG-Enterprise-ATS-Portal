from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.database import get_db_session
from backend.app.core.security import (
    create_access_token,
    get_current_user,
    hash_password,
    log_audit,
    require_admin,
    require_recruiter,
    verify_password,
)
from backend.app.models.entities import AuditLog, User

router = APIRouter()


class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=6, max_length=128)


class CreateRecruiterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=6, max_length=128)


class LoginRequest(BaseModel):
    email: str
    password: str


class UserPublic(BaseModel):
    id: str
    full_name: str
    email: str
    role: str
    is_active: bool = True
    created_by: Optional[str] = None
    created_at: Optional[str] = None


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserPublic


class AuditLogPublic(BaseModel):
    id: str
    actor_email: str
    action: str
    target_type: str
    target_id: Optional[str] = None
    details: str
    created_at: str


def _to_user_public(user: User) -> UserPublic:
    return UserPublic(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=user.role,
        is_active=bool(getattr(user, "is_active", True)),
        created_by=getattr(user, "created_by", None),
        created_at=user.created_at.isoformat() if getattr(user, "created_at", None) else None,
    )


@router.post("/register", response_model=AuthResponse, status_code=201)
async def register_candidate(payload: RegisterRequest, db: AsyncSession = Depends(get_db_session)):
    email = payload.email.strip().lower()
    existing = await db.execute(select(User).where(User.email == email))
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        full_name=payload.full_name.strip(),
        email=email,
        hashed_password=hash_password(payload.password),
        role="candidate",
        is_active=True,
        created_by="self_signup",
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)

    token = create_access_token(user.id, user.email, user.role)
    return AuthResponse(access_token=token, user=_to_user_public(user))


@router.post("/login", response_model=AuthResponse)
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db_session)):
    email = payload.email.strip().lower()
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    if not getattr(user, "is_active", True):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This recruiter account has been revoked by an administrator.",
        )

    token = create_access_token(user.id, user.email, user.role)
    return AuthResponse(access_token=token, user=_to_user_public(user))


@router.get("/me", response_model=UserPublic)
async def get_me(current_user: User = Depends(get_current_user)):
    return _to_user_public(current_user)


@router.post("/create-recruiter", response_model=UserPublic, status_code=201)
async def create_recruiter(
    payload: CreateRecruiterRequest,
    db: AsyncSession = Depends(get_db_session),
    current_recruiter: User = Depends(require_admin),
):
    email = payload.email.strip().lower()
    existing = await db.execute(select(User).where(User.email == email))
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    new_recruiter = User(
        full_name=payload.full_name.strip(),
        email=email,
        hashed_password=hash_password(payload.password),
        role="recruiter",
        is_active=True,
        created_by=current_recruiter.email,
    )
    db.add(new_recruiter)
    await db.commit()
    await db.refresh(new_recruiter)

    await log_audit(
        db,
        actor_email=current_recruiter.email,
        action="CREATE_RECRUITER",
        target_type="user",
        target_id=new_recruiter.id,
        details=f"Added recruiter account: {new_recruiter.full_name} ({new_recruiter.email})",
    )
    return _to_user_public(new_recruiter)


@router.get("/recruiters", response_model=List[UserPublic])
async def list_recruiters(
    db: AsyncSession = Depends(get_db_session),
    _current_recruiter: User = Depends(require_admin),
):
    result = await db.execute(
        select(User).where(User.role == "recruiter").order_by(desc(User.created_at))
    )
    return [_to_user_public(u) for u in result.scalars().all()]


@router.patch("/recruiters/{user_id}/revoke", response_model=UserPublic)
async def revoke_recruiter(
    user_id: str,
    db: AsyncSession = Depends(get_db_session),
    current_recruiter: User = Depends(require_admin),
):
    if user_id == current_recruiter.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot revoke your own active recruiter account.",
        )
    result = await db.execute(select(User).where(User.id == user_id, User.role == "recruiter"))
    target = result.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recruiter not found.")

    target.is_active = False
    await db.commit()
    await db.refresh(target)

    await log_audit(
        db,
        actor_email=current_recruiter.email,
        action="REVOKE_RECRUITER",
        target_type="user",
        target_id=target.id,
        details=f"Revoked access for recruiter: {target.full_name} ({target.email})",
    )
    return _to_user_public(target)


@router.patch("/recruiters/{user_id}/restore", response_model=UserPublic)
async def restore_recruiter(
    user_id: str,
    db: AsyncSession = Depends(get_db_session),
    current_recruiter: User = Depends(require_admin),
):
    result = await db.execute(select(User).where(User.id == user_id, User.role == "recruiter"))
    target = result.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recruiter not found.")

    target.is_active = True
    await db.commit()
    await db.refresh(target)

    await log_audit(
        db,
        actor_email=current_recruiter.email,
        action="RESTORE_RECRUITER",
        target_type="user",
        target_id=target.id,
        details=f"Restored access for recruiter: {target.full_name} ({target.email})",
    )
    return _to_user_public(target)


@router.get("/audit-logs", response_model=List[AuditLogPublic])
async def list_audit_logs(
    limit: int = 100,
    db: AsyncSession = Depends(get_db_session),
    _current_recruiter: User = Depends(require_admin),
):
    safe_limit = max(1, min(limit, 500))
    result = await db.execute(
        select(AuditLog).order_by(desc(AuditLog.created_at)).limit(safe_limit)
    )
    return [
        AuditLogPublic(
            id=row.id,
            actor_email=row.actor_email,
            action=row.action,
            target_type=row.target_type,
            target_id=row.target_id,
            details=row.details,
            created_at=row.created_at.isoformat() if row.created_at else "",
        )
        for row in result.scalars().all()
    ]


# --- Password Reset Flows (Admin-assisted for Recruiters + Self-service for Candidates) ---
import secrets
from datetime import datetime, timedelta, timezone

_RESET_TOKENS: dict[str, dict] = {}


class AdminResetPasswordRequest(BaseModel):
    new_password: str = Field(..., min_length=6, max_length=128)


class ForgotPasswordRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)


class ResetPasswordConfirmRequest(BaseModel):
    token: str = Field(..., min_length=6)
    new_password: str = Field(..., min_length=6, max_length=128)


@router.patch("/recruiters/{user_id}/reset-password")
async def admin_reset_recruiter_password(
    user_id: str,
    payload: AdminResetPasswordRequest,
    db: AsyncSession = Depends(get_db_session),
    current_admin: User = Depends(require_admin),
):
    result = await db.execute(select(User).where(User.id == user_id, User.role == "recruiter"))
    target = result.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recruiter not found.")

    target.hashed_password = hash_password(payload.new_password)
    await db.commit()

    await log_audit(
        db,
        actor_email=current_admin.email,
        action="RESET_RECRUITER_PASSWORD",
        target_type="user",
        target_id=target.id,
        details=f"Admin reset password for recruiter: {target.full_name} ({target.email})",
    )
    return {"status": "ok", "email": target.email, "message": "Recruiter password updated."}


@router.post("/forgot-password")
async def forgot_password(
    payload: ForgotPasswordRequest,
    db: AsyncSession = Depends(get_db_session),
):
    email = payload.email.strip().lower()
    result = await db.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()

    # For security, only candidates can self-reset via this endpoint
    if not user or user.role != "candidate":
        return {
            "status": "ok",
            "message": "If a candidate account exists for this email, a reset token has been generated.",
        }

    token = secrets.token_urlsafe(16)
    _RESET_TOKENS[token] = {
        "email": user.email,
        "expires_at": datetime.now(timezone.utc) + timedelta(minutes=15),
    }
    return {
        "status": "ok",
        "message": "Reset token generated (valid for 15 minutes).",
        "dev_reset_token": token,
    }


@router.post("/reset-password")
async def confirm_reset_password(
    payload: ResetPasswordConfirmRequest,
    db: AsyncSession = Depends(get_db_session),
):
    record = _RESET_TOKENS.get(payload.token.strip())
    if not record or datetime.now(timezone.utc) > record["expires_at"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired reset token.",
        )

    result = await db.execute(select(User).where(User.email == record["email"]))
    user = result.scalar_one_or_none()
    if not user or user.role != "candidate":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Candidate account not found.")

    user.hashed_password = hash_password(payload.new_password)
    await db.commit()
    _RESET_TOKENS.pop(payload.token.strip(), None)

    return {"status": "ok", "message": "Password reset successful. You can now sign in."}
