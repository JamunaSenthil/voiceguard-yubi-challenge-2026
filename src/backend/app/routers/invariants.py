"""Invariant Verification Rules Management & Live Rule Sandbox Endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import InvariantRule, User
from app.schemas import InvariantRuleCreate, InvariantRuleOut, InvariantRuleUpdate, InvariantTestRequest
from app.security import get_client_ip, get_current_user, record_audit_event, require_roles
from app.services.invariant_engine import verify_invariants
from app.services.transcription import segment_transcript_text

router = APIRouter(prefix="/invariants", tags=["Invariant Rules"])


@router.get("", response_model=list[InvariantRuleOut])
def list_invariant_rules(
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    return db.query(InvariantRule).order_by(InvariantRule.code.asc()).all()


@router.post("", response_model=InvariantRuleOut, status_code=status.HTTP_201_CREATED)
def create_invariant_rule(
    payload: InvariantRuleCreate,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    if db.query(InvariantRule).filter(InvariantRule.code == payload.code).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Rule code '{payload.code}' already exists")

    rule = InvariantRule(**payload.model_dump(), is_builtin=False, created_by=admin.username)
    db.add(rule)
    db.flush()
    record_audit_event(
        db,
        event_type="invariant_rule_created",
        actor_username=admin.username,
        actor_role=admin.role,
        resource_type="invariant_rule",
        resource_id=rule.code,
        severity="Info",
        action=f"Created invariant rule '{rule.code}: {rule.name}'",
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(rule)
    return rule


@router.patch("/{rule_id}", response_model=InvariantRuleOut)
def update_invariant_rule(
    rule_id: int,
    payload: InvariantRuleUpdate,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    rule = db.query(InvariantRule).filter(InvariantRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invariant rule not found")

    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(rule, field, val)

    record_audit_event(
        db,
        event_type="invariant_rule_updated",
        actor_username=admin.username,
        actor_role=admin.role,
        resource_type="invariant_rule",
        resource_id=rule.code,
        severity="Info",
        action=f"Updated invariant rule '{rule.code}' (enabled={rule.enabled}, severity={rule.severity})",
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(rule)
    return rule


@router.post("/{rule_id}/toggle", response_model=InvariantRuleOut)
def toggle_invariant_rule(
    rule_id: int,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    rule = db.query(InvariantRule).filter(InvariantRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invariant rule not found")

    rule.enabled = not rule.enabled
    record_audit_event(
        db,
        event_type="invariant_rule_toggled",
        actor_username=admin.username,
        actor_role=admin.role,
        resource_type="invariant_rule",
        resource_id=rule.code,
        severity="Info",
        action=f"{'Enabled' if rule.enabled else 'Disabled'} invariant rule '{rule.code}'",
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(rule)
    return rule


@router.delete("/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_invariant_rule(
    rule_id: int,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    rule = db.query(InvariantRule).filter(InvariantRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invariant rule not found")
    if rule.is_builtin:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Built-in regulatory invariant rules cannot be deleted; disable them instead.",
        )

    code = rule.code
    db.delete(rule)
    record_audit_event(
        db,
        event_type="invariant_rule_deleted",
        actor_username=admin.username,
        actor_role=admin.role,
        resource_type="invariant_rule",
        resource_id=code,
        severity="Medium",
        action=f"Deleted custom invariant rule '{code}'",
        ip_address=get_client_ip(request),
    )
    db.commit()


@router.post("/test")
def test_invariants_against_transcript(
    payload: InvariantTestRequest,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    segments, _ = segment_transcript_text(payload.transcript)
    if payload.rule_id is not None:
        rule = db.query(InvariantRule).filter(InvariantRule.id == payload.rule_id).first()
        if not rule:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invariant rule not found")
        rules = [rule]
    else:
        rules = db.query(InvariantRule).filter(InvariantRule.enabled.is_(True)).all()

    detections = verify_invariants(segments, rules)
    return {
        "segment_count": len(segments),
        "rules_evaluated": len(rules),
        "passed": len(detections) == 0,
        "violations": [
            {
                "rule_id": d.rule_id,
                "rule_name": d.rule_name,
                "category": d.category,
                "severity": d.severity,
                "confidence": d.confidence,
                "original_statement": d.original_statement,
                "highlighted_text": d.highlighted_text,
                "reason": d.reason,
                "corrective_action": d.corrective_action,
            }
            for d in detections
        ],
    }
