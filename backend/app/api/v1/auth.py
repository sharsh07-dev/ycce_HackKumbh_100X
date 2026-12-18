"""
Authentication & User Management endpoints for JalNetra Groundwater OS.
"""
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import (
    create_access_token,
    get_current_user,
    require_roles,
    verify_password,
)
from app.db.database import get_db
from app.db.models.groundwater import User

router = APIRouter(prefix="/auth", tags=["Authentication & RBAC"])


class LoginRequest(BaseModel):
    email: str
    password: str


class UserOut(BaseModel):
    id: str
    email: str
    full_name: str
    role: str
    district_scope: str | None = None
    is_active: bool


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


@router.post("/login", response_model=LoginResponse, summary="Authenticate user and issue JWT")
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> LoginResponse:
    email = payload.email.strip().lower()
    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if not user or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"code": "INVALID_CREDENTIALS", "message": "Invalid email or password."},
        )
    token = create_access_token(user)
    return LoginResponse(
        access_token=token,
        user=UserOut(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=user.role,
            district_scope=user.district_scope,
            is_active=user.is_active,
        ),
    )


@router.get("/me", response_model=UserOut, summary="Return current authenticated user and role")
def get_me(current_user: User = Depends(get_current_user)) -> UserOut:
    return UserOut(
        id=current_user.id,
        email=current_user.email,
        full_name=current_user.full_name,
        role=current_user.role,
        district_scope=current_user.district_scope,
        is_active=current_user.is_active,
    )


@router.get(
    "/users",
    response_model=List[UserOut],
    summary="List platform users for officer assignment and administration",
)
def list_users(
    current_user: User = Depends(require_roles("officer", "analyst", "admin")),
    db: Session = Depends(get_db),
) -> List[UserOut]:
    users = db.execute(select(User).order_by(User.role.asc())).scalars().all()
    return [
        UserOut(
            id=u.id,
            email=u.email,
            full_name=u.full_name,
            role=u.role,
            district_scope=u.district_scope,
            is_active=u.is_active,
        )
        for u in users
    ]
