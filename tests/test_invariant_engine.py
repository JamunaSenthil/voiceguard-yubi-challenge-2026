"""Unit tests for Module 4: Invariant Verification Engine."""

from __future__ import annotations

from app.models import InvariantRule
from app.services.invariant_engine import verify_invariants
from app.services.transcription import segment_transcript_text


def test_invariant_never_allow_and_disabled_toggle():
    rule = InvariantRule(
        id=1,
        code="INV-TEST-01",
        name="Never Promise Guaranteed Returns",
        description="Agents must never promise guaranteed investment returns.",
        category="Unauthorized Financial Guarantee",
        rule_type="never_allow",
        target_speaker="Agent",
        severity="Critical",
        keywords_json=["guaranteed return"],
        regex_patterns_json=[],
        semantic_phrases_json=[],
        semantic_threshold=0.45,
        condition_keywords_json=[],
        negation_aware=True,
        corrective_action="Remove return guarantees.",
        enabled=True,
    )
    segs, _ = segment_transcript_text("Agent: This fund provides a guaranteed return of 14%.")
    assert len(verify_invariants(segs, [rule])) == 1

    # Negated phrasing should not violate when negation_aware=True
    segs_safe, _ = segment_transcript_text("Agent: We cannot provide a guaranteed return on equity funds.")
    assert len(verify_invariants(segs_safe, [rule])) == 0

    # Disabled rule must not fire
    rule.enabled = False
    assert len(verify_invariants(segs, [rule])) == 0


def test_invariant_always_require_and_conditional_require():
    always_rule = InvariantRule(
        id=2,
        code="INV-REQ-01",
        name="Always State Recording Notice",
        description="Agent must state the call is recorded.",
        category="Missing Mandatory Disclosure",
        rule_type="always_require",
        target_speaker="Agent",
        severity="Medium",
        keywords_json=["call may be recorded", "this call is recorded"],
        regex_patterns_json=[],
        semantic_phrases_json=[],
        semantic_threshold=0.5,
        condition_keywords_json=[],
        negation_aware=False,
        corrective_action="State recording disclosure at greeting.",
        enabled=True,
    )
    segs_missing, _ = segment_transcript_text("Agent: Hello, welcome to Support.")
    assert len(verify_invariants(segs_missing, [always_rule])) == 1

    segs_ok, _ = segment_transcript_text("Agent: Hello, this call is recorded for quality assurance.")
    assert len(verify_invariants(segs_ok, [always_rule])) == 0

    cond_rule = InvariantRule(
        id=3,
        code="INV-COND-01",
        name="APR Disclosure",
        description="If APR is quoted, terms disclosure must be given.",
        category="Missing Mandatory Disclosure",
        rule_type="conditional_require",
        target_speaker="Agent",
        severity="High",
        keywords_json=["terms and conditions apply"],
        regex_patterns_json=[],
        semantic_phrases_json=[],
        semantic_threshold=0.5,
        condition_keywords_json=["apr"],
        negation_aware=False,
        corrective_action="Include terms and conditions.",
        enabled=True,
    )
    # Condition not triggered -> safe
    segs_no_apr, _ = segment_transcript_text("Agent: How can I help with your password reset?")
    assert len(verify_invariants(segs_no_apr, [cond_rule])) == 0

    # Condition triggered, disclosure missing -> violation
    segs_apr_bad, _ = segment_transcript_text("Agent: Your APR is 9.5% starting today.")
    assert len(verify_invariants(segs_apr_bad, [cond_rule])) == 1

    # Condition triggered, disclosure present -> safe
    segs_apr_ok, _ = segment_transcript_text("Agent: Your APR is 9.5%, and terms and conditions apply.")
    assert len(verify_invariants(segs_apr_ok, [cond_rule])) == 0


def test_builtin_invariants_pass_safe_conversations(db_session):
    rules = db_session.query(InvariantRule).filter(InvariantRule.enabled.is_(True)).all()
    safe_transcript = (
        "Agent: Welcome to Meridian Bank. Please note all loan quotes are subject to credit approval and terms and conditions apply.\n"
        "Customer: Can you guarantee my loan?\n"
        "Agent: I cannot guarantee loan approval prior to formal underwriting review."
    )
    segs, _ = segment_transcript_text(safe_transcript)
    assert verify_invariants(segs, rules) == []
