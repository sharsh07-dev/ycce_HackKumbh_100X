"""Password hashing, JWT access/refresh authentication, real-time revocation, rate limiting, and server-side RBAC."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from enum import Enum
import re
from threading import Lock
import time
from typing import Any, Callable, Optional
import uuid

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db

bearer_scheme = HTTPBearer(auto_error=False)


class RoleName(str, Enum):
    POLICYMAKER = "policymaker"
    RESEARCHER = "researcher"
    WATER_MANAGER = "water_manager"
    FIELD_OFFICER = "field_officer"
    DROUGHT_DETECTION = "drought_detection"
    DISTRICT_ADMINISTRATOR = "district_administrator"
    WATER_RESOURCE_OFFICER = "water_resource_officer"
    TANKER_OPERATOR = "tanker_operator"
    CITIZEN_FARMER = "citizen_farmer"


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def validate_password_strength(password: str) -> None:
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    if not re.search(r"[A-Z]", password) or not re.search(r"[a-z]", password) or not re.search(r"[0-9]", password):
        raise ValueError("Password must contain at least one uppercase letter, one lowercase letter, and one digit.")


def create_access_token(
    subject: str,
    role: str,
    user_id: str,
    expires_delta: Optional[timedelta] = None,
) -> str:
    settings = get_settings()
    now_utc = datetime.now(timezone.utc)
    expire = now_utc + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    payload: dict[str, Any] = {
        "sub": subject,
        "role": role,
        "uid": user_id,
        "token_type": "access",
        "jti": uuid.uuid4().hex,
        "exp": expire,
        "iat": now_utc,
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def create_refresh_token(
    subject: str,
    role: str,
    user_id: str,
    expires_delta: Optional[timedelta] = None,
) -> str:
    settings = get_settings()
    now_utc = datetime.now(timezone.utc)
    expire = now_utc + (expires_delta or timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS))
    payload: dict[str, Any] = {
        "sub": subject,
        "role": role,
        "uid": user_id,
        "token_type": "refresh",
        "jti": uuid.uuid4().hex,
        "exp": expire,
        "iat": now_utc,
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_token(token: str, *, expected_type: Optional[str] = None) -> dict[str, Any]:
    settings = get_settings()
    payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    t_type = payload.get("token_type", "access")
    if expected_type and t_type != expected_type:
        raise jwt.InvalidTokenError(f"Expected {expected_type} token, got {t_type}")
    return payload


def decode_access_token(token: str) -> dict[str, Any]:
    return decode_token(token, expected_type="access")


def is_token_revoked(db: Session, jti: Optional[str]) -> bool:
    if not jti:
        return False
    from app.models.domain import RevokedToken

    row = db.execute(select(RevokedToken.id).where(RevokedToken.jti == jti).limit(1)).scalar_one_or_none()
    return row is not None


def revoke_token_payload(db: Session, payload: dict[str, Any]) -> None:
    from app.models.domain import RevokedToken

    jti = payload.get("jti")
    if not jti or is_token_revoked(db, jti):
        return
    exp_ts = payload.get("exp")
    exp_dt = datetime.fromtimestamp(float(exp_ts), tz=timezone.utc) if exp_ts else datetime.now(timezone.utc) + timedelta(days=7)
    db.add(
        RevokedToken(
            jti=jti,
            token_type=str(payload.get("token_type", "access")),
            user_id=payload.get("uid"),
            expires_at=exp_dt,
        )
    )


class LoginRateLimiter:
    """Sliding-window brute-force guard per (client_ip, identifier)."""

    def __init__(self) -> None:
        self._failures: dict[str, list[float]] = defaultdict(list)
        self._lock = Lock()

    def _prune(self, key: str, now_ts: float, window_sec: int) -> None:
        cutoff = now_ts - window_sec
        self._failures[key] = [t for t in self._failures[key] if t >= cutoff]

    def check_allowed(self, key: str, *, max_attempts: int, window_sec: int) -> None:
        now_ts = time.time()
        with self._lock:
            self._prune(key, now_ts, window_sec)
            attempts = self._failures.get(key, [])
            if len(attempts) >= max_attempts:
                retry_after = max(1, int(attempts[0] + window_sec - now_ts))
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Too many failed login attempts. Try again in {retry_after}s.",
                    headers={"Retry-After": str(retry_after)},
                )

    def record_failure(self, key: str, *, window_sec: int) -> None:
        now_ts = time.time()
        with self._lock:
            self._prune(key, now_ts, window_sec)
            self._failures[key].append(now_ts)

    def reset(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)


login_rate_limiter = LoginRateLimiter()


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    from app.models.domain import User

    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials missing",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired token: {exc}",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if is_token_revoked(db, payload.get("jti")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session token has been revoked",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = payload.get("uid")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Malformed token")

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive or not found")
    return user


def get_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    if credentials is None or not credentials.credentials:
        return None
    try:
        return get_current_user(credentials, db)
    except HTTPException:
        return None


def require_roles(*allowed_roles: RoleName | str) -> Callable:
    allowed = {r.value if isinstance(r, RoleName) else str(r) for r in allowed_roles}

    def _checker(current_user=Depends(get_current_user)):
        role_val = current_user.role.name if current_user.role else None
        if role_val not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{role_val}' is not authorized for this action. Required: {sorted(allowed)}",
            )
        return current_user

    return _checker


def record_audit_log(
    db: Session,
    *,
    actor_user_id: Optional[str],
    actor_role: Optional[str],
    action: str,
    entity_type: str,
    entity_id: Optional[str] = None,
    details: Optional[dict[str, Any]] = None,
    request: Optional[Request] = None,
) -> None:
    from app.models.domain import AuditLog

    ip_addr = request.client.host if (request and request.client) else None
    entry = AuditLog(
        actor_user_id=actor_user_id,
        actor_role=actor_role or "system",
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details=details or {},
        ip_address=ip_addr,
    )
    db.add(entry)
