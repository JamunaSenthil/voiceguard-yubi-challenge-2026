"""Audit Logs Query & Export Endpoints."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AuditLog, User
from app.schemas import AuditLogOut
from app.security import get_current_user

router = APIRouter(prefix="/audit", tags=["Audit Logs"])


@router.get("", response_model=list[AuditLogOut])
def list_audit_logs(
    event_type: Optional[str] = Query(default=None),
    severity: Optional[str] = Query(default=None),
    actor: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    q = db.query(AuditLog)
    if event_type and event_type != "all":
        q = q.filter(AuditLog.event_type == event_type)
    if severity and severity != "all":
        q = q.filter(AuditLog.severity == severity)
    if actor:
        q = q.filter(AuditLog.actor_username.ilike(f"%{actor.strip()}%"))
    if search:
        term = f"%{search.strip()}%"
        q = q.filter((AuditLog.action.ilike(term)) | (AuditLog.resource_id.ilike(term)))
    return q.order_by(AuditLog.created_at.desc()).limit(limit).all()
