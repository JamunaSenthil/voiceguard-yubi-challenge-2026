"""Pydantic v2 request and response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


SeverityLevel = Literal["Critical", "High", "Medium", "Low"]
RiskLevel = Literal["Critical", "High", "Medium", "Low", "Safe"]
RoleType = Literal["admin", "reviewer", "auditor"]
RuleType = Literal["never_allow", "always_require", "conditional_require"]
TrafficType = Literal["production", "simulation", "evaluation"]


# ---------- Auth & Users ----------

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: "UserOut"


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=64)
    password: str = Field(..., min_length=4, max_length=128)


class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$")
    email: str = Field(..., min_length=5, max_length=128)
    full_name: str = Field(..., min_length=2, max_length=128)
    password: str = Field(..., min_length=6, max_length=128)
    role: RoleType = "reviewer"


class UserUpdate(BaseModel):
    email: Optional[str] = Field(default=None, min_length=5, max_length=128)
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=128)
    role: Optional[RoleType] = None
    is_active: Optional[bool] = None
    password: Optional[str] = Field(default=None, min_length=6, max_length=128)


class UserOut(BaseModel):
    id: int
    username: str
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime
    last_login_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


# ---------- Transcript & Conversations ----------

class SegmentOut(BaseModel):
    id: int
    segment_index: int
    speaker: str
    start_time_sec: float
    end_time_sec: float
    text: str
    masked_text: str
    sentiment_label: str
    intent_label: str
    entities_json: list[dict[str, Any]] = []

    model_config = {"from_attributes": True}


class ViolationOut(BaseModel):
    id: int
    conversation_id: int
    segment_id: Optional[int] = None
    fingerprint: str
    source_engine: str
    category: str
    rule_id: Optional[int] = None
    rule_name: str
    severity: str
    confidence: float
    original_statement: str
    highlighted_text: str
    span_start: int
    span_end: int
    reason: str
    corrective_action: str
    is_pii: bool
    pii_type: Optional[str] = None
    masked_evidence: Optional[str] = None
    status: str
    reviewed_by: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class ConversationSummaryOut(BaseModel):
    id: int
    external_call_id: str
    title: str
    channel: str
    traffic_type: str
    audio_filename: Optional[str] = None
    duration_seconds: float
    stt_engine: Optional[str] = None
    stt_confidence: Optional[float] = None
    overall_risk_score: float
    risk_level: str
    violation_count: int
    compliance_passed: bool
    processing_latency_ms: float
    status: str
    reviewer_status: str
    reviewed_by: Optional[str] = None
    created_by: str
    created_at: datetime

    model_config = {"from_attributes": True}


class ConversationDetailOut(ConversationSummaryOut):
    raw_transcript: str
    masked_transcript: str
    reviewer_notes: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    segments: list[SegmentOut] = []
    violations: list[ViolationOut] = []


class ManualAnalyzeRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=255)
    transcript: str = Field(..., min_length=5, max_length=200000)
    external_call_id: Optional[str] = Field(default=None, max_length=64)
    duration_seconds: Optional[float] = Field(default=None, ge=0.0, le=86400.0)
    traffic_type: TrafficType = "production"
    allow_duplicate: bool = False


class ConversationReviewRequest(BaseModel):
    reviewer_status: Literal["pending", "confirmed", "false_positive", "resolved"]
    reviewer_notes: Optional[str] = Field(default=None, max_length=2000)


class ViolationReviewRequest(BaseModel):
    status: Literal["open", "confirmed", "false_positive", "mitigated"]


# ---------- Invariant Rules ----------

class InvariantRuleBase(BaseModel):
    code: str = Field(..., min_length=2, max_length=32, pattern=r"^[A-Z0-9_-]+$")
    name: str = Field(..., min_length=3, max_length=128)
    description: str = Field(..., min_length=5, max_length=2000)
    category: str = Field(..., min_length=2, max_length=64)
    rule_type: RuleType
    target_speaker: Literal["Agent", "Customer", "Any"] = "Agent"
    severity: SeverityLevel = "High"
    keywords_json: list[str] = []
    regex_patterns_json: list[str] = []
    semantic_phrases_json: list[str] = []
    semantic_threshold: float = Field(default=0.42, ge=0.1, le=0.99)
    condition_keywords_json: list[str] = []
    negation_aware: bool = True
    corrective_action: str = Field(..., min_length=5, max_length=1000)
    enabled: bool = True


class InvariantRuleCreate(InvariantRuleBase):
    pass


class InvariantRuleUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=3, max_length=128)
    description: Optional[str] = Field(default=None, min_length=5, max_length=2000)
    category: Optional[str] = Field(default=None, min_length=2, max_length=64)
    rule_type: Optional[RuleType] = None
    target_speaker: Optional[Literal["Agent", "Customer", "Any"]] = None
    severity: Optional[SeverityLevel] = None
    keywords_json: Optional[list[str]] = None
    regex_patterns_json: Optional[list[str]] = None
    semantic_phrases_json: Optional[list[str]] = None
    semantic_threshold: Optional[float] = Field(default=None, ge=0.1, le=0.99)
    condition_keywords_json: Optional[list[str]] = None
    negation_aware: Optional[bool] = None
    corrective_action: Optional[str] = Field(default=None, min_length=5, max_length=1000)
    enabled: Optional[bool] = None


class InvariantRuleOut(InvariantRuleBase):
    id: int
    is_builtin: bool
    created_by: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class InvariantTestRequest(BaseModel):
    transcript: str = Field(..., min_length=3, max_length=20000)
    rule_id: Optional[int] = None


# ---------- Simulation & Evaluation ----------

class SimulationRequest(BaseModel):
    name: str = Field(default="100K/Day Capacity Benchmark", min_length=3, max_length=128)
    total_calls: int = Field(default=250, ge=10, le=5000)
    target_daily_calls: int = Field(default=100000, ge=1000, le=5000000)
    batch_size: int = Field(default=50, ge=5, le=500)
    concurrency: int = Field(default=16, ge=1, le=64)
    violation_rate: float = Field(default=0.28, ge=0.0, le=1.0)
    persist_records: bool = True
    use_redis_queue: bool = False


class SimulationRunOut(BaseModel):
    id: int
    name: str
    target_daily_calls: int
    batch_size: int
    concurrency: int
    queue_backend: str
    status: str
    total_calls: int
    processed_calls: int
    failed_calls: int
    violation_calls: int
    total_violations: int
    avg_latency_ms: float
    p95_latency_ms: float
    p99_latency_ms: float
    throughput_cps: float
    projected_daily_capacity: int
    error_rate: float
    duration_seconds: float
    summary_json: dict[str, Any] = {}
    created_by: str
    created_at: datetime
    completed_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


# ---------- Audit & Settings ----------

class AuditLogOut(BaseModel):
    id: int
    event_type: str
    actor_username: str
    actor_role: str
    resource_type: str
    resource_id: str
    severity: str
    action: str
    details_json: dict[str, Any] = {}
    ip_address: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class SystemSettingUpdate(BaseModel):
    value_json: dict[str, Any]
    description: Optional[str] = None


class SystemSettingOut(BaseModel):
    key: str
    value_json: dict[str, Any]
    description: str
    updated_by: str
    updated_at: datetime

    model_config = {"from_attributes": True}
