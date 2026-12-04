"""Enterprise Dashboard Analytics Endpoints."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.security import get_current_user
from app.services.analytics import compute_dashboard_metrics

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/dashboard")
def get_dashboard_analytics(
    traffic_type: Optional[str] = Query(default="production", pattern="^(production|simulation|evaluation|all)$"),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    return compute_dashboard_metrics(db, traffic_type=traffic_type)
