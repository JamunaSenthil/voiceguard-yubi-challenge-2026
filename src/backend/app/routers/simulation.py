"""Large-Scale Workload Simulation, Benchmarking, and Model Evaluation Endpoints."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Conversation, SimulationRun, User
from app.schemas import SimulationRequest, SimulationRunOut
from app.security import get_client_ip, get_current_user, record_audit_event, require_roles
from app.services.evaluator import run_labeled_evaluation
from app.services.simulator import execute_simulation_run

router = APIRouter(prefix="/simulation", tags=["Simulation & Evaluation"])


@router.get("/runs", response_model=list[SimulationRunOut])
def list_simulation_runs(
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    return db.query(SimulationRun).order_by(SimulationRun.created_at.desc()).limit(50).all()


@router.get("/runs/{run_id}", response_model=SimulationRunOut)
def get_simulation_run(
    run_id: int,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    run = db.query(SimulationRun).filter(SimulationRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Simulation run not found")
    return run


@router.post("/run", response_model=SimulationRunOut, status_code=status.HTTP_202_ACCEPTED)
async def start_simulation_run(
    payload: SimulationRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "reviewer")),
):
    run = SimulationRun(
        name=payload.name,
        target_daily_calls=payload.target_daily_calls,
        batch_size=payload.batch_size,
        concurrency=payload.concurrency,
        queue_backend="redis_queue" if payload.use_redis_queue else "async_memory_queue",
        status="queued",
        total_calls=payload.total_calls,
        created_by=user.username,
        summary_json={"simulated_workload": True},
    )
    db.add(run)
    db.flush()
    record_audit_event(
        db,
        event_type="simulation_started",
        actor_username=user.username,
        actor_role=user.role,
        resource_type="simulation_run",
        resource_id=str(run.id),
        severity="Info",
        action=f"Launched simulation benchmark '{payload.name}' ({payload.total_calls} calls, concurrency={payload.concurrency})",
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(run)

    asyncio.create_task(
        execute_simulation_run(
            run.id,
            total_calls=payload.total_calls,
            batch_size=payload.batch_size,
            concurrency=payload.concurrency,
            violation_rate=payload.violation_rate,
            persist_records=payload.persist_records,
            use_redis_queue=payload.use_redis_queue,
        )
    )
    return run


@router.delete("/clear-simulated", status_code=status.HTTP_200_OK)
def clear_simulated_records(
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    deleted = db.query(Conversation).filter(Conversation.traffic_type == "simulation").delete(synchronize_session=False)
    record_audit_event(
        db,
        event_type="simulation_records_cleared",
        actor_username=admin.username,
        actor_role=admin.role,
        resource_type="simulation",
        resource_id="all",
        severity="Info",
        action=f"Cleared {deleted} simulated conversation records",
        ip_address=get_client_ip(request),
    )
    db.commit()
    return {"deleted_simulated_conversations": deleted}


@router.get("/evaluate")
def evaluate_detection_accuracy(
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    """Run live precision, recall, F1, FPR, FNR, and latency benchmark on labeled ground-truth calls."""
    return run_labeled_evaluation(db)
