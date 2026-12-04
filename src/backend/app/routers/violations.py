"""Violation Reports, Privacy Monitoring, and Export Endpoints."""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Conversation, User, Violation
from app.schemas import ViolationOut, ViolationReviewRequest
from app.security import get_client_ip, get_current_user, record_audit_event, require_roles

router = APIRouter(prefix="/violations", tags=["Violations & Privacy"])


@router.get("", response_model=list[ViolationOut])
def list_violations(
    traffic_type: Optional[str] = Query(default="production"),
    severity: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    source_engine: Optional[str] = Query(default=None),
    is_pii: Optional[bool] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    q = db.query(Violation).join(Conversation, Violation.conversation_id == Conversation.id)
    if traffic_type and traffic_type != "all":
        q = q.filter(Conversation.traffic_type == traffic_type)
    if severity and severity != "all":
        q = q.filter(Violation.severity == severity)
    if category and category != "all":
        q = q.filter(Violation.category == category)
    if source_engine and source_engine != "all":
        q = q.filter(Violation.source_engine == source_engine)
    if is_pii is not None:
        q = q.filter(Violation.is_pii.is_(is_pii))
    if status_filter and status_filter != "all":
        q = q.filter(Violation.status == status_filter)
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(
            (Violation.rule_name.ilike(term))
            | (Violation.reason.ilike(term))
            | (Violation.category.ilike(term))
        )
    return q.order_by(Violation.created_at.desc()).limit(limit).all()


@router.get("/privacy-summary")
def privacy_monitoring_summary(
    traffic_type: Optional[str] = Query(default="production"),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    q = (
        db.query(Violation)
        .join(Conversation, Violation.conversation_id == Conversation.id)
        .filter(Violation.is_pii.is_(True))
    )
    if traffic_type and traffic_type != "all":
        q = q.filter(Conversation.traffic_type == traffic_type)
    rows = q.order_by(Violation.created_at.desc()).all()

    by_pii_type: dict[str, int] = {}
    by_severity: dict[str, int] = {"Critical": 0, "High": 0, "Medium": 0, "Low": 0}
    for r in rows:
        ptype = r.pii_type or "OTHER"
        by_pii_type[ptype] = by_pii_type.get(ptype, 0) + 1
        by_severity[r.severity] = by_severity.get(r.severity, 0) + 1

    return {
        "total_privacy_alerts": len(rows),
        "by_pii_type": [{"pii_type": k, "count": v} for k, v in sorted(by_pii_type.items(), key=lambda x: -x[1])],
        "by_severity": by_severity,
        "recent_alerts": [
            {
                "id": r.id,
                "conversation_id": r.conversation_id,
                "pii_type": r.pii_type,
                "severity": r.severity,
                "confidence": r.confidence,
                "rule_name": r.rule_name,
                "masked_evidence": r.masked_evidence or "[REDACTED]",
                "reason": r.reason,
                "corrective_action": r.corrective_action,
                "status": r.status,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows[:100]
        ],
    }


@router.patch("/{violation_id}/status", response_model=ViolationOut)
def update_violation_status(
    violation_id: int,
    payload: ViolationReviewRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "reviewer")),
):
    v = db.query(Violation).filter(Violation.id == violation_id).first()
    if not v:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Violation not found")

    v.status = payload.status
    v.reviewed_by = user.username
    v.reviewed_at = datetime.now(timezone.utc)

    record_audit_event(
        db,
        event_type="violation_status_updated",
        actor_username=user.username,
        actor_role=user.role,
        resource_type="violation",
        resource_id=str(v.id),
        severity="Info",
        action=f"Marked violation #{v.id} ({v.rule_name}) as '{payload.status}'",
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(v)
    return v


@router.get("/export/csv")
def export_violations_csv(
    traffic_type: Optional[str] = Query(default="production"),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    q = db.query(Violation).join(Conversation, Violation.conversation_id == Conversation.id)
    if traffic_type and traffic_type != "all":
        q = q.filter(Conversation.traffic_type == traffic_type)
    rows = q.order_by(Violation.created_at.desc()).limit(2000).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "id",
            "conversation_id",
            "source_engine",
            "category",
            "rule_name",
            "severity",
            "confidence",
            "status",
            "is_pii",
            "pii_type",
            "highlighted_text",
            "reason",
            "corrective_action",
            "created_at",
        ]
    )
    for r in rows:
        writer.writerow(
            [
                r.id,
                r.conversation_id,
                r.source_engine,
                r.category,
                r.rule_name,
                r.severity,
                r.confidence,
                r.status,
                r.is_pii,
                r.pii_type or "",
                r.masked_evidence if r.is_pii else r.highlighted_text,
                r.reason,
                r.corrective_action,
                r.created_at.isoformat(),
            ]
        )
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=violation_reports.csv"},
    )
