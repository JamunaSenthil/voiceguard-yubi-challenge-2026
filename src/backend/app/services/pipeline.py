"""End-to-End Verification Pipeline Orchestrator."""

from __future__ import annotations

import hashlib
import math
import re
import time
import uuid
from typing import Optional

from sqlalchemy.orm import Session

from app.models import Conversation, InvariantRule, TranscriptSegment, Violation
from app.security import record_audit_event
from app.services.explainability import build_explainable_violation_records
from app.services.invariant_engine import verify_invariants
from app.services.llm_verifier import verify_with_llm
from app.services.nlp_analyzer import analyze_segment_nlp
from app.services.policy_detector import detect_policy_violations
from app.services.privacy_detector import detect_privacy_violations, mask_sensitive_text
from app.services.risk_classifier import assess_conversation_risk
from app.services.transcription import ParsedSegment, TranscriptionResult, segment_transcript_text


class DuplicateConversationError(Exception):
    """Raised when an identical conversation transcript is submitted and duplicates are disallowed."""

    def __init__(self, existing_id: int, external_call_id: str) -> None:
        self.existing_id = existing_id
        self.external_call_id = external_call_id
        super().__init__(f"Duplicate conversation already processed as {external_call_id} (id={existing_id})")



_MIN_STT_CONFIDENCE = 0.60
_NOISE_MARKER_RE = re.compile(
    r"\[(?:inaudible|unclear|unintelligible|crosstalk|noise|static|muffled|garbled|silence|music|unknown)\]",
    re.IGNORECASE,
)
_FILLER_WORDS = {"uh", "uhh", "um", "umm", "hmm", "hm", "er", "err", "ah", "mhm"}


def _intelligible_words(text: str) -> list[str]:
    """Extract intelligible alphanumeric words after stripping noise/inaudible markers."""
    cleaned = _NOISE_MARKER_RE.sub(" ", text)
    words = re.findall(r"[a-zA-Z0-9']+", cleaned)
    return [w for w in words if w.lower() not in _FILLER_WORDS]


def _is_reliable_transcription(
    transcription: TranscriptionResult,
    segments: list[ParsedSegment],
    channel: str,
) -> bool:
    """Reject transcripts that have not passed reliable speech verification."""

    raw_transcript = transcription.raw_transcript.strip()

    if not raw_transcript or not any(char.isalnum() for char in raw_transcript):
        return False

    if "[untranscribed audio:" in raw_transcript.lower():
        return False

    if transcription.stt_engine == "acoustic_metadata_only":
        return False

    # Voice recordings must be independently cross-checked.
    if channel == "voice_audio" and not transcription.stt_cross_checked:
        return False

    # Matching independent hypotheses can establish consensus
    # even when the speech recognition library provides no confidence score.
    if transcription.stt_confidence is None:
        if not (
            transcription.stt_engine == "speech_recognition_consensus"
            and transcription.stt_cross_checked
        ):
            return False
    else:
        try:
            confidence = float(transcription.stt_confidence)
        except (TypeError, ValueError, OverflowError):
            return False
        if not math.isfinite(confidence) or not _MIN_STT_CONFIDENCE <= confidence <= 1.0:
            return False

    # Reject transcripts dominated by noise/inaudible markers or filler gibberish.
    noise_markers = _NOISE_MARKER_RE.findall(raw_transcript)
    segment_text = " ".join(seg.text for seg in segments) if segments else raw_transcript
    intelligible = _intelligible_words(segment_text)

    if len(intelligible) < 3:
        return False

    if noise_markers:
        noise_ratio = len(noise_markers) / (len(noise_markers) + len(intelligible))
        if noise_ratio >= 0.4 or (len(noise_markers) >= 2 and len(intelligible) < 5):
            return False

    # Reject transcripts with excessive repetition.
    normalized_words = [word.lower().strip(".,!?;:") for word in intelligible]
    if len(normalized_words) >= 6:
        unique_ratio = len(set(normalized_words)) / len(normalized_words)
        if unique_ratio < 0.35:
            return False

    return any(
        bool(_intelligible_words(segment.text))
        for segment in segments
    )



def run_verification_pipeline(
    db: Session,
    *,
    title: str,
    channel: str,
    transcription: TranscriptionResult,
    traffic_type: str = "production",
    external_call_id: Optional[str] = None,
    audio_filename: Optional[str] = None,
    simulation_run_id: Optional[int] = None,
    created_by: str = "system",
    actor_role: str = "admin",
    ip_address: Optional[str] = None,
    allow_duplicate: bool = False,
    rules_cache: Optional[list[InvariantRule]] = None,
    write_audit_log: bool = True,
) -> Conversation:
    """Execute the full 11-stage safety & invariant verification pipeline and persist results."""
    t_start = time.perf_counter()

    call_id = external_call_id or f"CALL-{uuid.uuid4().hex[:10].upper()}"
    segments = transcription.segments
    if not segments and transcription.raw_transcript.strip():
        segments, _ = segment_transcript_text(transcription.raw_transcript)
    transcription_reliable = _is_reliable_transcription(transcription, segments, channel)

    transcript_for_hash = transcription.raw_transcript.strip()
    if not transcription_reliable:
        transcript_for_hash = f"{transcript_for_hash}\0{call_id}"
    content_hash = hashlib.sha256(transcript_for_hash.encode("utf-8")).hexdigest()
    if transcription_reliable and not allow_duplicate and traffic_type == "production":
        existing = (
            db.query(Conversation)
            .filter(Conversation.content_hash == content_hash, Conversation.traffic_type == "production")
            .first()
        )
        if existing:
            raise DuplicateConversationError(existing.id, existing.external_call_id)

    # Stage 5: NLP Analysis per segment
    nlp_results = [analyze_segment_nlp(seg.text) for seg in segments]

    # Stage 6: Policy Violation Detection
    policy_detections = detect_policy_violations(segments, nlp_results)

    # Stage 7: Privacy & Security Detection + Masking
    privacy_detections, masked_seg_texts = detect_privacy_violations(segments)
    masked_transcript = mask_sensitive_text(transcription.raw_transcript)

    # Stage 8: Invariant Verification Engine
    rules = rules_cache if rules_cache is not None else db.query(InvariantRule).filter(InvariantRule.enabled.is_(True)).all()
    invariant_detections = verify_invariants(segments, rules)

    # Optional Stage 8b: LLM Secondary Verification (no-op unless OPENAI_API_KEY is configured)
    llm_detections = verify_with_llm(segments)

    # Stage 9: Risk Classification & Deduplication
    assessment = assess_conversation_risk(
        policy_detections + privacy_detections + invariant_detections + llm_detections
    )

    # Stage 10: Explainable Report Building
    explainable_violations = build_explainable_violation_records(assessment)

    elapsed_ms = round((time.perf_counter() - t_start) * 1000.0, 2)

    # Stage 11: Database Storage
    conv = Conversation(
        external_call_id=call_id,
        title=title,
        channel=channel,
        traffic_type=traffic_type,
        simulation_run_id=simulation_run_id,
        audio_filename=audio_filename,
        duration_seconds=transcription.duration_seconds,
        raw_transcript=transcription.raw_transcript,
        masked_transcript=masked_transcript,
        stt_engine=transcription.stt_engine,
        stt_confidence=transcription.stt_confidence,
        overall_risk_score=assessment.overall_risk_score,
        risk_level=assessment.risk_level if transcription_reliable else "Inconclusive",
        violation_count=len(explainable_violations),
        compliance_passed=transcription_reliable and assessment.compliance_passed,
        processing_latency_ms=elapsed_ms,
        status="completed" if transcription_reliable else "inconclusive",
        content_hash=content_hash,
        created_by=created_by,
    )
    db.add(conv)
    db.flush()

    segment_id_map: dict[int, int] = {}
    for seg, nlp_res, masked_text in zip(segments, nlp_results, masked_seg_texts):
        seg_row = TranscriptSegment(
            conversation_id=conv.id,
            segment_index=seg.segment_index,
            speaker=seg.speaker,
            start_time_sec=seg.start_time_sec,
            end_time_sec=seg.end_time_sec,
            text=seg.text,
            masked_text=masked_text,
            sentiment_label=nlp_res.sentiment_label,
            intent_label=nlp_res.intent_label,
            entities_json=nlp_res.entities,
        )
        db.add(seg_row)
        db.flush()
        segment_id_map[seg.segment_index] = seg_row.id

    for idx, v in enumerate(explainable_violations):
        det = assessment.deduplicated_detections[idx]
        seg_id = segment_id_map.get(det.segment_index) if det.segment_index is not None else None
        v_row = Violation(
            conversation_id=conv.id,
            segment_id=seg_id,
            **v,
        )
        db.add(v_row)

        if write_audit_log:
            record_audit_event(
                db,
                event_type="violation_detected",
                actor_username=created_by,
                actor_role=actor_role,
                resource_type="conversation",
                resource_id=conv.external_call_id,
                severity=v["severity"],
                action=f"Detected {v['category']} ({v['rule_name']})",
                details={
                    "conversation_id": conv.id,
                    "rule_name": v["rule_name"],
                    "confidence": v["confidence"],
                    "source_engine": v["source_engine"],
                    "is_pii": v["is_pii"],
                },
                ip_address=ip_address,
            )

    if write_audit_log and not transcription_reliable:
        record_audit_event(
            db,
            event_type="conversation_verification_inconclusive",
            actor_username=created_by,
            actor_role=actor_role,
            resource_type="conversation",
            resource_id=conv.external_call_id,
            severity="Warning",
            action="Conversation verification inconclusive due to unreliable transcription",
            details={
                "conversation_id": conv.id,
                "stt_engine": transcription.stt_engine,
                "stt_confidence": transcription.stt_confidence,
                "stt_notice": transcription.stt_notice,
                "latency_ms": elapsed_ms,
            },
            ip_address=ip_address,
        )
    elif write_audit_log and not explainable_violations:
        record_audit_event(
            db,
            event_type="conversation_verified_safe",
            actor_username=created_by,
            actor_role=actor_role,
            resource_type="conversation",
            resource_id=conv.external_call_id,
            severity="Info",
            action="Conversation verified compliant (0 violations)",
            details={"conversation_id": conv.id, "latency_ms": elapsed_ms},
            ip_address=ip_address,
        )

    db.commit()
    db.refresh(conv)
    return conv