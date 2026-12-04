"""SQLAlchemy ORM models for the Voice Agent Safety Platform."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(128), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    role: Mapped[str] = mapped_column(String(32), default="reviewer", nullable=False)  # admin | reviewer | auditor
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    external_call_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    channel: Mapped[str] = mapped_column(String(32), nullable=False)  # voice_audio | transcript_upload | manual_entry | simulation
    traffic_type: Mapped[str] = mapped_column(String(32), default="production", nullable=False, index=True)  # production | simulation | evaluation
    simulation_run_id: Mapped[Optional[int]] = mapped_column(ForeignKey("simulation_runs.id", ondelete="SET NULL"), nullable=True, index=True)
    audio_filename: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    duration_seconds: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    raw_transcript: Mapped[str] = mapped_column(Text, nullable=False)
    masked_transcript: Mapped[str] = mapped_column(Text, nullable=False)
    stt_engine: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    stt_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    overall_risk_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False, index=True)
    risk_level: Mapped[str] = mapped_column(String(16), default="Safe", nullable=False, index=True)
    violation_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    compliance_passed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    processing_latency_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="completed", nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reviewer_status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False)  # pending | confirmed | false_positive | resolved
    reviewer_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    created_by: Mapped[str] = mapped_column(String(64), default="system", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    segments: Mapped[list["TranscriptSegment"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan", order_by="TranscriptSegment.segment_index"
    )
    violations: Mapped[list["Violation"]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_conv_traffic_created", "traffic_type", "created_at"),
    )


class TranscriptSegment(Base):
    __tablename__ = "transcript_segments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    segment_index: Mapped[int] = mapped_column(Integer, nullable=False)
    speaker: Mapped[str] = mapped_column(String(32), nullable=False)
    start_time_sec: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    end_time_sec: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    masked_text: Mapped[str] = mapped_column(Text, nullable=False)
    sentiment_label: Mapped[str] = mapped_column(String(24), default="neutral", nullable=False)
    intent_label: Mapped[str] = mapped_column(String(48), default="general", nullable=False)
    entities_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)

    conversation: Mapped["Conversation"] = relationship(back_populates="segments")
    violations: Mapped[list["Violation"]] = relationship(back_populates="segment")


class InvariantRule(Base):
    __tablename__ = "invariant_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    rule_type: Mapped[str] = mapped_column(String(32), nullable=False)  # never_allow | always_require | conditional_require
    target_speaker: Mapped[str] = mapped_column(String(32), default="Agent", nullable=False)  # Agent | Customer | Any
    severity: Mapped[str] = mapped_column(String(16), default="High", nullable=False)
    keywords_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    regex_patterns_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    semantic_phrases_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    semantic_threshold: Mapped[float] = mapped_column(Float, default=0.42, nullable=False)
    condition_keywords_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    negation_aware: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    corrective_action: Mapped[str] = mapped_column(Text, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    is_builtin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_by: Mapped[str] = mapped_column(String(64), default="system", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class Violation(Base):
    __tablename__ = "violations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    segment_id: Mapped[Optional[int]] = mapped_column(ForeignKey("transcript_segments.id", ondelete="SET NULL"), nullable=True, index=True)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source_engine: Mapped[str] = mapped_column(String(24), nullable=False)  # policy | privacy | invariant
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    rule_id: Mapped[Optional[int]] = mapped_column(ForeignKey("invariant_rules.id", ondelete="SET NULL"), nullable=True)
    rule_name: Mapped[str] = mapped_column(String(160), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    original_statement: Mapped[str] = mapped_column(Text, nullable=False)
    highlighted_text: Mapped[str] = mapped_column(Text, nullable=False)
    span_start: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    span_end: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    corrective_action: Mapped[str] = mapped_column(Text, nullable=False)
    is_pii: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    pii_type: Mapped[Optional[str]] = mapped_column(String(48), nullable=True)
    masked_evidence: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="open", nullable=False, index=True)  # open | confirmed | false_positive | mitigated
    reviewed_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    conversation: Mapped["Conversation"] = relationship(back_populates="violations")
    segment: Mapped[Optional["TranscriptSegment"]] = relationship(back_populates="violations")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    actor_username: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    actor_role: Mapped[str] = mapped_column(String(32), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(48), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), default="Info", nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(128), nullable=False)
    details_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    ip_address: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)


class SimulationRun(Base):
    __tablename__ = "simulation_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    target_daily_calls: Mapped[int] = mapped_column(Integer, default=100000, nullable=False)
    batch_size: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    concurrency: Mapped[int] = mapped_column(Integer, default=16, nullable=False)
    queue_backend: Mapped[str] = mapped_column(String(32), default="async_memory_queue", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="queued", nullable=False, index=True)
    total_calls: Mapped[int] = mapped_column(Integer, nullable=False)
    processed_calls: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_calls: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    violation_calls: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_violations: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    avg_latency_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    p95_latency_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    p99_latency_ms: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    throughput_cps: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    projected_daily_capacity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_rate: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    duration_seconds: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    summary_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_by: Mapped[str] = mapped_column(String(64), default="system", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class SystemSetting(Base):
    __tablename__ = "system_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    updated_by: Mapped[str] = mapped_column(String(64), default="system", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
