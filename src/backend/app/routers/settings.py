"""System Settings & Runtime Integration Capabilities Endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import SystemSetting, User
from app.schemas import SystemSettingOut, SystemSettingUpdate
from app.security import get_client_ip, get_current_user, record_audit_event, require_roles
from app.services.nlp_analyzer import get_nlp_capabilities
from app.services.simulator import _check_redis_available
from app.services.transcription import get_stt_capabilities

router = APIRouter(prefix="/settings", tags=["System Settings"])


@router.get("", response_model=list[SystemSettingOut])
def list_settings(
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    return db.query(SystemSetting).order_by(SystemSetting.key.asc()).all()


@router.put("/{key}", response_model=SystemSettingOut)
def upsert_setting(
    key: str,
    payload: SystemSettingUpdate,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    row = db.query(SystemSetting).filter(SystemSetting.key == key).first()
    if row:
        row.value_json = payload.value_json
        if payload.description is not None:
            row.description = payload.description
        row.updated_by = admin.username
    else:
        row = SystemSetting(
            key=key,
            value_json=payload.value_json,
            description=payload.description or "",
            updated_by=admin.username,
        )
        db.add(row)

    record_audit_event(
        db,
        event_type="setting_updated",
        actor_username=admin.username,
        actor_role=admin.role,
        resource_type="system_setting",
        resource_id=key,
        severity="Info",
        action=f"Updated system setting '{key}'",
        details={"value": payload.value_json},
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(row)
    return row


@router.get("/capabilities/status")
def get_system_capabilities(_user: User = Depends(get_current_user)):
    """Report honest, live availability of NLP, Speech-to-Text, Redis, and optional LLM integrations."""
    redis_connected = _check_redis_available()
    db_backend = "postgresql" if settings.database_url.startswith("postgres") else "sqlite_wal"
    return {
        "database_backend": db_backend,
        "nlp": get_nlp_capabilities(),
        "speech_to_text": get_stt_capabilities(),
        "queue_and_cache": {
            "redis_configured": bool(settings.redis_url),
            "redis_connected": redis_connected,
            "async_in_memory_queue_active": True,
        },
        "security": {
            "jwt_auth": "HS256",
            "password_hashing": "PBKDF2-HMAC-SHA256 (200k rounds)",
            "rbac_roles": ["admin", "reviewer", "auditor"],
            "pii_masking_active": True,
        },
    }
