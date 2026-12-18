"""Authentication, token refresh/revocation, registration, password updates, user administration & audit log routes."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials
import jwt
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    RoleName,
    bearer_scheme,
    create_access_token,
    create_refresh_token,
    decode_token,
    get_current_user,
    hash_password,
    is_token_revoked,
    login_rate_limiter,
    record_audit_log,
    require_roles,
    revoke_token_payload,
    validate_password_strength,
    verify_password,
)
from app.db.session import get_db
from app.models.domain import AuditLog, Role, User

router = APIRouter(prefix="/auth", tags=["Authentication & RBAC"])


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, description="Username or official email address")
    password: str = Field(..., min_length=1)


class RefreshRequest(BaseModel):
    refresh_token: str


class LogoutRequest(BaseModel):
    refresh_token: Optional[str] = None


class DevQuickLoginRequest(BaseModel):
    username: str


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=60)
    email: str = Field(..., min_length=5, max_length=160)
    full_name: str = Field(..., min_length=2, max_length=160)
    password: str = Field(..., min_length=8)
    role: str = "researcher"
    district: str = "Nagpur"
    preferred_language: str = "en"


class AdminCreateUserRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=60)
    email: str = Field(..., min_length=5, max_length=160)
    full_name: str = Field(..., min_length=2, max_length=160)
    password: str = Field(..., min_length=8)
    role: str
    district: str = "Nagpur"
    preferred_language: str = "en"


class UpdateUserStatusRequest(BaseModel):
    is_active: bool


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=8)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    expires_in: int
    token_type: str = "bearer"
    user: dict


def _serialize_user(user: User) -> dict:
    role_name = user.role.name if user.role else "researcher"
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "full_name": user.full_name,
        "role": role_name,
        "permissions": user.role.permissions if user.role else [],
        "district": user.district,
        "preferred_language": user.preferred_language,
        "is_active": user.is_active,
    }


def _issue_session(user: User) -> TokenResponse:
    settings = get_settings()
    role_name = user.role.name if user.role else "researcher"
    access_token = create_access_token(subject=user.username, role=role_name, user_id=user.id)
    refresh_token = create_refresh_token(subject=user.username, role=role_name, user_id=user.id)
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=_serialize_user(user),
    )


@router.get("/config")
def auth_client_config():
    settings = get_settings()
    return {
        "environment": settings.APP_ENV,
        "demo_quick_login_enabled": settings.demo_quick_login_enabled,
        "self_registration_enabled": settings.ALLOW_SELF_REGISTRATION,
        "access_token_expire_minutes": settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        "refresh_token_expire_days": settings.REFRESH_TOKEN_EXPIRE_DAYS,
    }


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    ident = payload.username.strip()
    client_ip = request.client.host if (request and request.client) else "local"
    rate_key = f"{client_ip}:{ident.lower()}"

    login_rate_limiter.check_allowed(
        rate_key,
        max_attempts=settings.LOGIN_MAX_ATTEMPTS,
        window_sec=settings.LOGIN_LOCKOUT_SECONDS,
    )

    user = db.execute(
        select(User).where(or_(User.username == ident, User.email == ident))
    ).scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        login_rate_limiter.record_failure(rate_key, window_sec=settings.LOGIN_LOCKOUT_SECONDS)
        record_audit_log(
            db,
            actor_user_id=user.id if user else None,
            actor_role=user.role.name if (user and user.role) else "anonymous",
            action="LOGIN_FAILED",
            entity_type="user",
            entity_id=user.id if user else None,
            details={"identifier": ident},
            request=request,
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username/email or password")

    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User account is deactivated")

    login_rate_limiter.reset(rate_key)
    role_name = user.role.name if user.role else "researcher"
    record_audit_log(
        db,
        actor_user_id=user.id,
        actor_role=role_name,
        action="USER_LOGIN",
        entity_type="user",
        entity_id=user.id,
        request=request,
    )
    db.commit()
    return _issue_session(user)


@router.post("/dev-quick-login", response_model=TokenResponse)
def dev_quick_login(payload: DevQuickLoginRequest, request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    if not settings.demo_quick_login_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Quick role switch is disabled outside local development environments.",
        )
    user = db.execute(select(User).where(User.username == payload.username.strip())).scalar_one_or_none()
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Demo account unavailable or inactive")

    record_audit_log(
        db,
        actor_user_id=user.id,
        actor_role=user.role.name if user.role else "researcher",
        action="DEV_QUICK_LOGIN",
        entity_type="user",
        entity_id=user.id,
        request=request,
    )
    db.commit()
    return _issue_session(user)


@router.post("/refresh", response_model=TokenResponse)
def refresh_session(payload: RefreshRequest, db: Session = Depends(get_db)):
    try:
        decoded = decode_token(payload.refresh_token, expected_type="refresh")
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=f"Invalid or expired refresh token: {exc}") from exc

    if is_token_revoked(db, decoded.get("jti")):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token has already been revoked")

    user_id = decoded.get("uid")
    user = db.get(User, user_id) if user_id else None
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive or not found")

    # Rotate refresh token cleanly
    revoke_token_payload(db, decoded)
    db.commit()
    return _issue_session(user)


@router.post("/logout")
def logout_session(
    payload: Optional[LogoutRequest] = None,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    request: Request = None,
    db: Session = Depends(get_db),
):
    actor_uid: Optional[str] = None
    actor_role: str = "system"

    if credentials and credentials.credentials:
        try:
            acc = decode_token(credentials.credentials, expected_type="access")
            actor_uid = acc.get("uid")
            actor_role = str(acc.get("role", "system"))
            revoke_token_payload(db, acc)
        except jwt.PyJWTError:
            pass

    if payload and payload.refresh_token:
        try:
            ref = decode_token(payload.refresh_token, expected_type="refresh")
            if not actor_uid:
                actor_uid = ref.get("uid")
                actor_role = str(ref.get("role", "system"))
            revoke_token_payload(db, ref)
        except jwt.PyJWTError:
            pass

    record_audit_log(
        db,
        actor_user_id=actor_uid,
        actor_role=actor_role,
        action="USER_LOGOUT",
        entity_type="user",
        entity_id=actor_uid,
        request=request,
    )
    db.commit()
    return {"status": "logged_out"}


@router.post("/register", response_model=TokenResponse)
def register_account(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    if not settings.ALLOW_SELF_REGISTRATION:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Self-registration is disabled in this deployment.")

    req_role = payload.role.strip().lower()
    if req_role == RoleName.POLICYMAKER.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Policymaker accounts require administrator provisioning under System Administration.",
        )
    if req_role not in {
        RoleName.RESEARCHER.value,
        RoleName.WATER_MANAGER.value,
        RoleName.FIELD_OFFICER.value,
        RoleName.DROUGHT_DETECTION.value,
    }:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Unsupported role '{payload.role}'")

    try:
        validate_password_strength(payload.password)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    uname = payload.username.strip()
    email = payload.email.strip().lower()
    dup = db.execute(select(User).where(or_(User.username == uname, User.email == email))).scalar_one_or_none()
    if dup is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username or email is already registered.")

    role_row = db.execute(select(Role).where(Role.name == req_role)).scalar_one_or_none()
    if role_row is None:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Requested role not seeded.")

    new_user = User(
        username=uname,
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role_id=role_row.id,
        district=payload.district.strip(),
        preferred_language=payload.preferred_language.strip().lower(),
        is_active=True,
    )
    db.add(new_user)
    db.flush()
    db.refresh(new_user)
    record_audit_log(
        db,
        actor_user_id=new_user.id,
        actor_role=req_role,
        action="USER_REGISTERED",
        entity_type="user",
        entity_id=new_user.id,
        details={"username": uname, "email": email, "role": req_role},
        request=request,
    )
    db.commit()
    return _issue_session(new_user)


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Current password is incorrect")
    try:
        validate_password_strength(payload.new_password)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    current_user.password_hash = hash_password(payload.new_password)
    record_audit_log(
        db,
        actor_user_id=current_user.id,
        actor_role=current_user.role.name if current_user.role else "user",
        action="PASSWORD_CHANGED",
        entity_type="user",
        entity_id=current_user.id,
    )
    db.commit()
    return {"status": "password_updated"}


@router.get("/me")
def me(current_user: User = Depends(get_current_user)):
    return _serialize_user(current_user)


@router.get("/users")
def list_users(
    role: Optional[str] = None,
    current_user: User = Depends(require_roles(RoleName.POLICYMAKER, RoleName.WATER_MANAGER)),
    db: Session = Depends(get_db),
):
    q = select(User).join(Role, User.role_id == Role.id).order_by(User.created_at.desc())
    if role:
        q = q.where(Role.name == role)
    users = db.execute(q).scalars().all()
    return [_serialize_user(u) for u in users]


@router.post("/users")
def admin_create_user(
    payload: AdminCreateUserRequest,
    current_user: User = Depends(require_roles(RoleName.POLICYMAKER)),
    db: Session = Depends(get_db),
):
    req_role = payload.role.strip().lower()
    role_row = db.execute(select(Role).where(Role.name == req_role)).scalar_one_or_none()
    if role_row is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid role '{payload.role}'")
    try:
        validate_password_strength(payload.password)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    uname = payload.username.strip()
    email = payload.email.strip().lower()
    if db.execute(select(User).where(or_(User.username == uname, User.email == email))).scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username or email already exists.")

    u = User(
        username=uname,
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role_id=role_row.id,
        district=payload.district.strip(),
        preferred_language=payload.preferred_language.strip().lower(),
        is_active=True,
    )
    db.add(u)
    db.flush()
    db.refresh(u)
    record_audit_log(
        db,
        actor_user_id=current_user.id,
        actor_role=current_user.role.name if current_user.role else "policymaker",
        action="USER_PROVISIONED",
        entity_type="user",
        entity_id=u.id,
        details={"username": uname, "role": req_role, "district": u.district},
    )
    db.commit()
    return _serialize_user(u)


@router.patch("/users/{user_id}/status")
def admin_update_user_status(
    user_id: str,
    payload: UpdateUserStatusRequest,
    current_user: User = Depends(require_roles(RoleName.POLICYMAKER)),
    db: Session = Depends(get_db),
):
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if target.id == current_user.id and not payload.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot deactivate your own active session.")

    target.is_active = payload.is_active
    record_audit_log(
        db,
        actor_user_id=current_user.id,
        actor_role=current_user.role.name if current_user.role else "policymaker",
        action="USER_STATUS_UPDATED",
        entity_type="user",
        entity_id=target.id,
        details={"username": target.username, "is_active": payload.is_active},
    )
    db.commit()
    return _serialize_user(target)


@router.get("/audit-logs")
def get_audit_logs(
    limit: int = 100,
    current_user: User = Depends(require_roles(RoleName.POLICYMAKER, RoleName.WATER_MANAGER, RoleName.RESEARCHER)),
    db: Session = Depends(get_db),
):
    rows = db.execute(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(min(limit, 500))).scalars().all()
    return [
        {
            "id": r.id,
            "actor_user_id": r.actor_user_id,
            "actor_role": r.actor_role,
            "action": r.action,
            "entity_type": r.entity_type,
            "entity_id": r.entity_id,
            "details": r.details,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]
