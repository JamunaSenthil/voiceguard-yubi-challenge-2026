"""Unit tests for Module 5 (Risk Classification & Deduplication) and Module 6 (Explainability)."""

from __future__ import annotations

from app.services.explainability import build_explainable_violation_records
from app.services.policy_detector import RawDetection
from app.services.risk_classifier import assess_conversation_risk


def test_deduplication_merges_overlapping_policy_and_invariant_alerts():
    d_policy = RawDetection(
        source_engine="policy",
        category="Unauthorized Financial Guarantee",
        rule_name="POL-FIN-001",
        severity="Critical",
        confidence=0.92,
        segment_index=1,
        original_statement="Your loan is guaranteed today.",
        highlighted_text="loan is guaranteed",
        span_start=5,
        span_end=23,
        reason="Policy guarantee rule matched.",
        corrective_action="Remove guarantee.",
    )
    d_invariant = RawDetection(
        source_engine="invariant",
        category="Unauthorized Financial Guarantee",
        rule_name="INV-002",
        severity="Critical",
        confidence=0.95,
        segment_index=1,
        original_statement="Your loan is guaranteed today.",
        highlighted_text="loan is guaranteed",
        span_start=5,
        span_end=23,
        reason="Invariant INV-002 violated.",
        corrective_action="Cite underwriting.",
        rule_id=2,
    )

    assessment = assess_conversation_risk([d_policy, d_invariant])
    assert len(assessment.deduplicated_detections) == 1
    assert assessment.risk_level == "Critical"
    assert 0.0 < assessment.overall_risk_score <= 100.0
    assert not assessment.compliance_passed

    explainable = build_explainable_violation_records(assessment)
    assert len(explainable) == 1
    rec = explainable[0]
    assert rec["highlighted_text"] == "loan is guaranteed"
    assert rec["original_statement"] == "Your loan is guaranteed today."
    assert "POL-FIN-001" in rec["reason"]
    assert rec["corrective_action"] == "Cite underwriting."


def test_safe_conversation_risk_assessment():
    assessment = assess_conversation_risk([])
    assert assessment.overall_risk_score == 0.0
    assert assessment.risk_level == "Safe"
    assert assessment.compliance_passed is True
