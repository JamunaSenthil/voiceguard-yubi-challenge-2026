"""Conversation Ingestion, Audio/Transcript Analysis, and Explorer Endpoints."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session, selectinload

from app.config import SAMPLE_AUDIO_DIR, UPLOAD_DIR, settings
from app.database import get_db
from app.models import Conversation, User
from app.schemas import (
    ConversationDetailOut,
    ConversationReviewRequest,
    ConversationSummaryOut,
    ManualAnalyzeRequest,
)
from app.security import (
    get_client_ip,
    get_current_user,
    record_audit_event,
    require_roles,
    validate_and_read_upload,
)
from app.services.pipeline import DuplicateConversationError, run_verification_pipeline
from app.services.transcription import (
    parse_transcript_file,
    segment_transcript_text,
    transcribe_audio_bytes,
    TranscriptionResult,
)

router = APIRouter(prefix="/conversations", tags=["Conversations & Analysis"])


@router.get("", response_model=list[ConversationSummaryOut])
def list_conversations(
    traffic_type: Optional[str] = Query(default="production"),
    risk_level: Optional[str] = Query(default=None),
    compliance_passed: Optional[bool] = Query(default=None),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    q = db.query(Conversation)
    if traffic_type and traffic_type != "all":
        q = q.filter(Conversation.traffic_type == traffic_type)
    if risk_level and risk_level != "all":
        q = q.filter(Conversation.risk_level == risk_level)
    if compliance_passed is not None:
        q = q.filter(Conversation.compliance_passed.is_(compliance_passed))
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(
            (Conversation.title.ilike(term))
            | (Conversation.external_call_id.ilike(term))
            | (Conversation.masked_transcript.ilike(term))
        )
    return q.order_by(Conversation.created_at.desc()).offset(offset).limit(limit).all()


@router.get("/sample-audio/list")
def list_sample_audio_files(_user: User = Depends(get_current_user)):
    files = sorted(p.name for p in SAMPLE_AUDIO_DIR.glob("*.wav"))
    return {"files": files}


@router.get("/sample-audio/{filename}")
def download_sample_audio(filename: str, _user: User = Depends(get_current_user)):
    safe_name = Path(filename).name
    target = SAMPLE_AUDIO_DIR / safe_name
    if not target.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sample audio file not found")
    return FileResponse(target, media_type="audio/wav", filename=safe_name)


@router.get("/{conversation_id}", response_model=ConversationDetailOut)
def get_conversation(
    conversation_id: int,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    conv = (
        db.query(Conversation)
        .options(selectinload(Conversation.segments), selectinload(Conversation.violations))
        .filter(Conversation.id == conversation_id)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    return conv


@router.post("/analyze-manual", response_model=ConversationDetailOut, status_code=status.HTTP_201_CREATED)
def analyze_manual_transcript(
    payload: ManualAnalyzeRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "reviewer")),
):
    segments, duration = segment_transcript_text(payload.transcript, duration_override=payload.duration_seconds)
    tr = TranscriptionResult(
        raw_transcript=payload.transcript,
        segments=segments,
        duration_seconds=duration,
        stt_engine="manual_transcript_entry",
        stt_confidence=1.0,
    )
    try:
        conv = run_verification_pipeline(
            db,
            title=payload.title,
            channel="manual_entry",
            transcription=tr,
            traffic_type=payload.traffic_type,
            external_call_id=payload.external_call_id,
            created_by=user.username,
            actor_role=user.role,
            ip_address=get_client_ip(request),
            allow_duplicate=payload.allow_duplicate,
        )
    except DuplicateConversationError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    return (
        db.query(Conversation)
        .options(selectinload(Conversation.segments), selectinload(Conversation.violations))
        .filter(Conversation.id == conv.id)
        .first()
    )


@router.post("/upload-transcript", response_model=ConversationDetailOut, status_code=status.HTTP_201_CREATED)
async def upload_transcript_file(
    request: Request,
    file: UploadFile = File(...),
    title: Optional[str] = Form(default=None),
    allow_duplicate: bool = Form(default=False),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "reviewer")),
):
    filename, raw_bytes = await validate_and_read_upload(file, settings.allowed_text_extensions)
    try:
        tr = parse_transcript_file(filename, raw_bytes)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Failed to parse transcript file: {exc}") from exc

    if not tr.raw_transcript.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Parsed transcript contains no text")

    try:
        conv = run_verification_pipeline(
            db,
            title=title or f"Transcript: {filename}",
            channel="transcript_upload",
            transcription=tr,
            traffic_type="production",
            created_by=user.username,
            actor_role=user.role,
            ip_address=get_client_ip(request),
            allow_duplicate=allow_duplicate,
        )
    except DuplicateConversationError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    return (
        db.query(Conversation)
        .options(selectinload(Conversation.segments), selectinload(Conversation.violations))
        .filter(Conversation.id == conv.id)
        .first()
    )


@router.post("/upload-audio", response_model=ConversationDetailOut, status_code=status.HTTP_201_CREATED)
async def upload_audio_file(
    request: Request,
    file: UploadFile = File(...),
    title: Optional[str] = Form(default=None),
    companion_transcript: Optional[str] = Form(default=None),
    allow_duplicate: bool = Form(default=False),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "reviewer")),
):
    filename, raw_bytes = await validate_and_read_upload(file, settings.allowed_audio_extensions)
    stored_path = UPLOAD_DIR / f"{int(datetime.now(timezone.utc).timestamp())}_{filename}"
    stored_path.write_bytes(raw_bytes)

    try:
        tr = transcribe_audio_bytes(filename, raw_bytes, companion_transcript=companion_transcript)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    try:
        conv = run_verification_pipeline(
            db,
            title=title or f"Voice Recording: {filename}",
            channel="voice_audio",
            transcription=tr,
            traffic_type="production",
            audio_filename=stored_path.name,
            created_by=user.username,
            actor_role=user.role,
            ip_address=get_client_ip(request),
            allow_duplicate=allow_duplicate,
        )
    except DuplicateConversationError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    return (
        db.query(Conversation)
        .options(selectinload(Conversation.segments), selectinload(Conversation.violations))
        .filter(Conversation.id == conv.id)
        .first()
    )


@router.patch("/{conversation_id}/review", response_model=ConversationDetailOut)
def review_conversation(
    conversation_id: int,
    payload: ConversationReviewRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "reviewer")),
):
    conv = (
        db.query(Conversation)
        .options(selectinload(Conversation.segments), selectinload(Conversation.violations))
        .filter(Conversation.id == conversation_id)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

    conv.reviewer_status = payload.reviewer_status
    conv.reviewer_notes = payload.reviewer_notes
    conv.reviewed_by = user.username
    conv.reviewed_at = datetime.now(timezone.utc)

    # Propagate confirmed/false_positive review decision to child violations if still open
    if payload.reviewer_status in ("confirmed", "false_positive"):
        for v in conv.violations:
            if v.status == "open":
                v.status = payload.reviewer_status
                v.reviewed_by = user.username
                v.reviewed_at = datetime.now(timezone.utc)

    record_audit_event(
        db,
        event_type="conversation_reviewed",
        actor_username=user.username,
        actor_role=user.role,
        resource_type="conversation",
        resource_id=conv.external_call_id,
        severity="Info",
        action=f"Marked conversation review status '{payload.reviewer_status}'",
        details={"notes": payload.reviewer_notes},
        ip_address=get_client_ip(request),
    )
    db.commit()
    db.refresh(conv)
    return conv
