"""Authentication and User/Role Management Endpoints."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import User
from app.schemas import LoginRequest, TokenResponse, UserCreate, UserOut, UserUpdate
from app.security import (
    create_access_token,
    get_client_ip,
    get_current_user,
    hash_password,
    record_audit_event,
    require_roles,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["Authentication & Users"])


@router.post("/local-demo", response_model=TokenResponse)
def local_demo_login(request: Request, db: Session = Depends(get_db)):
    if not settings.local_demo_mode or request.url.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")

    user = db.query(User).filter(User.username == "admin").first()
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Local demo admin account is unavailable",
        )

    record_audit_event(
        db,
        event_type="auth_local_demo",
        actor_username=user.username,
        actor_role=user.role,
        resource_type="auth",
        resource_id=user.username,
        action="Started local demo session",
        ip_address=get_client_ip(request),
    )
    db.commit()
    return TokenResponse(access_token=create_access_token(user), user=UserOut.model_validate(user))


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == payload.username).first()
    if not user or not verify_password(payload.password, user.password_hash):
        record_audit_event(
            db,
            event_type="auth_failed",
            actor_username=payload.username,
            actor_role="anonymous",
            resource_type="auth",
            resource_id=payload.username,
            severity="Medium",
            action="Failed login attempt",
            ip_address=get_client_ip(request),
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is disabled",
        )

    user.last_login_at = datetime.now(timezone.utc)
    record_audit_event(
        db,
        event_type="auth_login",
        actor_username=user.username,
        actor_role=user.role,
        resource_type="user",
        resource_id=str(user.id),
        severity="Info",
        action="User signed in",
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(user)

    token = create_access_token(user)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user


@router.get("/users", response_model=list[UserOut])
def list_users(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("admin")),
):
    return db.query(User).order_by(User.id.asc()).all()


@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    if db.query(User).filter((User.username == payload.username) | (User.email == payload.email)).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username or email already exists")

    user = User(
        username=payload.username,
        email=payload.email,
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        role=payload.role,
        is_active=True,
    )
    db.add(user)
    db.flush()
    record_audit_event(
        db,
        event_type="user_created",
        actor_username=admin.username,
        actor_role=admin.role,
        resource_type="user",
        resource_id=str(user.id),
        severity="Info",
        action=f"Created user '{user.username}' with role '{user.role}'",
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(user)
    return user


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    payload: UserUpdate,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    if user.id == admin.id and payload.is_active is False:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot deactivate your own account")

    if payload.email is not None:
        user.email = payload.email
    if payload.full_name is not None:
        user.full_name = payload.full_name
    if payload.role is not None:
        user.role = payload.role
    if payload.is_active is not None:
        user.is_active = payload.is_active
    if payload.password is not None:
        user.password_hash = hash_password(payload.password)

    record_audit_event(
        db,
        event_type="user_updated",
        actor_username=admin.username,
        actor_role=admin.role,
        resource_type="user",
        resource_id=str(user.id),
        severity="Info",
        action=f"Updated user '{user.username}' (role={user.role}, active={user.is_active})",
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(user)
    return user


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(
    user_id: int,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if user.id == admin.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot delete your own account")

    username = user.username
    db.delete(user)
    record_audit_event(
        db,
        event_type="user_deleted",
        actor_username=admin.username,
        actor_role=admin.role,
        resource_type="user",
        resource_id=str(user_id),
        severity="Medium",
        action=f"Deleted user '{username}'",
        ip_address=get_client_ip(request),
    )
    db.commit()
