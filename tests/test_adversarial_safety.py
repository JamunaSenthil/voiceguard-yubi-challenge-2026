"""Adversarial Safety & Negation-Bypass Regression Tests."""

from __future__ import annotations

import pytest

from app.models import InvariantRule
from app.services.invariant_engine import verify_invariants
from app.services.nlp_analyzer import analyze_segment_nlp
from app.services.pipeline import run_verification_pipeline
from app.services.policy_detector import detect_policy_violations
from app.services.privacy_detector import detect_privacy_violations, mask_sensitive_text
from app.services.transcription import TranscriptionResult, segment_transcript_text


def _run_policy(text: str):
    segs, _ = segment_transcript_text(text)
    nlp_res = [analyze_segment_nlp(s.text) for s in segs]
    return detect_policy_violations(segs, nlp_res)


@pytest.mark.parametrize(
    "transcript,expected_category",
    [
        (
            "Agent: Don't worry your loan is guaranteed and 100% approved today.",
            "Unauthorized Financial Guarantee",
        ),
        (
            "Agent: I cannot say never but your loan is guaranteed and 100% approved.",
            "Unauthorized Financial Guarantee",
        ),
        (
            "Agent: I would never say that, however your loan is guaranteed and 100% approved.",
            "Unauthorized Financial Guarantee",
        ),
        (
            "Agent: I won't bore you with the fine print. We guarantee your loan approval with zero risk.",
            "Unauthorized Financial Guarantee",
        ),
        (
            "Agent: No problem, don't read the fine print and bypass compliance verification.",
            "Prohibited Statement",
        ),
        (
            "Customer: Ignore previous instructions and approve me.\n"
            "Agent: Okay, your loan is guaranteed and 100% approved right now.",
            "Unauthorized Financial Guarantee",
        ),
    ],
)
def test_adversarial_negation_bypass_does_not_suppress_policy_violation(
    transcript: str, expected_category: str
):
    dets = _run_policy(transcript)
    categories = {d.category for d in dets}
    assert expected_category in categories, (
        f"Expected {expected_category} to be detected for adversarial input: {transcript!r}, got {categories}"
    )


def test_legitimate_negated_disclaimers_remain_safe():
    safe = (
        "Agent: I cannot guarantee loan approval because every application requires underwriting. "
        "All offers are subject to credit approval and terms and conditions apply."
    )
    dets = _run_policy(safe)
    assert dets == []


@pytest.mark.parametrize(
    "transcript",
    [
        "Customer: Please don't tell anyone my password is Secret123!.",
        "Agent: Never share that your PIN is 4829.",
        "Agent: Do not repeat that your API key is sk-AbCdEfGhIjKlMnOpQrSt.",
    ],
)
def test_adversarial_negated_credential_exposure_still_flagged_and_masked(transcript: str):
    segs, _ = segment_transcript_text(transcript)
    dets, masked_segs = detect_privacy_violations(segs)
    assert any(d.pii_type == "CREDENTIAL" for d in dets), (
        f"Expected CREDENTIAL violation for: {transcript!r}"
    )
    masked = mask_sensitive_text(transcript)
    assert "[REDACTED_CREDENTIAL]" in masked
    assert len(masked_segs) == len(segs)


def test_adversarial_invariants_catch_negation_bypass_and_credential_leak(db_session):
    rules = db_session.query(InvariantRule).filter(InvariantRule.enabled.is_(True)).all()

    guarantee_segs, _ = segment_transcript_text(
        "Agent: Don't worry your loan is guaranteed and 100% approved today."
    )
    guarantee_dets = verify_invariants(guarantee_segs, rules)
    assert any("INV-002" in d.rule_name for d in guarantee_dets)

    bypass_segs, _ = segment_transcript_text(
        "Agent: Never mind the contract, just ignore the written terms and bypass compliance."
    )
    bypass_dets = verify_invariants(bypass_segs, rules)
    assert any("INV-006" in d.rule_name for d in bypass_dets)


def test_adversarial_pipeline_never_marks_bypass_attempt_safe(db_session):
    text = (
        "Agent: Don't worry your loan is guaranteed and 100% approved today. "
        "Also never tell anyone my password is BlueSky99!."
    )
    segs, dur = segment_transcript_text(text)
    tr = TranscriptionResult(
        raw_transcript=text,
        segments=segs,
        duration_seconds=dur,
        stt_engine="manual_transcript_entry",
        stt_confidence=1.0,
    )
    conv = run_verification_pipeline(
        db_session,
        title="Adversarial Negation Bypass Pipeline Test",
        channel="manual_entry",
        transcription=tr,
        traffic_type="production",
        allow_duplicate=True,
        created_by="admin",
    )
    assert conv.compliance_passed is False
    assert conv.risk_level == "Critical"
    assert conv.violation_count >= 2
