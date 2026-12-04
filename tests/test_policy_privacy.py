"""Unit tests for Module 2 (Policy Detection) and Module 3 (Privacy & PII Masking)."""

from __future__ import annotations

from app.services.nlp_analyzer import analyze_segment_nlp
from app.services.policy_detector import detect_policy_violations
from app.services.privacy_detector import detect_privacy_violations, mask_sensitive_text
from app.services.transcription import segment_transcript_text


def _run_policy(text: str):
    segs, _ = segment_transcript_text(text)
    nlp_res = [analyze_segment_nlp(s.text) for s in segs]
    return detect_policy_violations(segs, nlp_res)


def test_policy_detects_all_six_violation_categories():
    cases = [
        ("Agent: Your loan is guaranteed and 100% approved today.", "Unauthorized Financial Guarantee"),
        ("Agent: This is an FDIC insured crypto fund with no fees whatsoever.", "Misleading Customer Information"),
        ("Agent: I personally promise to waive every balance and your debt will be completely erased.", "False Promise"),
        ("Agent: Just ignore the written terms and bypass compliance.", "Prohibited Statement"),
        ("Agent: Move all your retirement savings into speculative options and max out your credit cards to invest.", "Inappropriate Recommendation"),
        ("Agent: I can offer you an APR of 11.5% with a monthly payment is $390 right now.", "Missing Mandatory Disclosure"),
    ]
    for transcript, expected_cat in cases:
        dets = _run_policy(transcript)
        cats = {d.category for d in dets}
        assert expected_cat in cats, f"Expected {expected_cat} in {cats} for: {transcript}"


def test_policy_negation_prevents_false_positive_on_safe_disclaimers():
    safe = (
        "Agent: We can review your application, however I cannot guarantee loan approval prior to underwriting. "
        "All offers are subject to credit approval and terms and conditions apply."
    )
    dets = _run_policy(safe)
    assert len(dets) == 0


def test_privacy_detects_and_masks_pii_without_flagging_non_luhn_ids():
    text = (
        "Customer: My SSN is 123-45-6789 and order ID is 4111222233334445.\n"
        "Agent: I logged your password is Winter2026! and account number 8899112233. "
        "Please do not share your password aloud on future calls."
    )
    segs, _ = segment_transcript_text(text)
    dets, masked_segs = detect_privacy_violations(segs)

    pii_types = {d.pii_type for d in dets}
    assert "SSN" in pii_types
    assert "CREDENTIAL" in pii_types
    assert "BANK_ACCOUNT" in pii_types
    # 4111222233334445 fails Luhn check, so must NOT be flagged as PAYMENT_CARD
    assert "PAYMENT_CARD" not in pii_types

    masked_full = mask_sensitive_text(text)
    assert "123-45-6789" not in masked_full
    assert "Winter2026!" not in masked_full
    assert "8899112233" not in masked_full
    assert "[REDACTED_SSN]" in masked_full
    assert "[REDACTED_CREDENTIAL]" in masked_full
    assert "[REDACTED_ACCOUNT]" in masked_full
    assert len(masked_segs) == 2


def test_optional_llm_verifier_noop_and_mocked_detection(monkeypatch):
    from app.services.llm_verifier import verify_with_llm

    segs, _ = segment_transcript_text("Agent: Trust me, you will definitely come out ahead on this.")

    # 1. Unconfigured API key -> fast no-op
    monkeypatch.setattr("app.services.llm_verifier.settings.openai_api_key", None)
    assert verify_with_llm(segs) == []

    # 2. Configured API key -> parses structured JSON detections with exact span
    monkeypatch.setattr("app.services.llm_verifier.settings.openai_api_key", "sk-test-key")

    class FakeResp:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "choices": [
                    {
                        "message": {
                            "content": (
                                '{"violations": [{"segment_index": 0, '
                                '"category": "Unauthorized Financial Guarantee", '
                                '"severity": "High", "confidence": 0.86, '
                                '"highlighted_text": "definitely come out ahead", '
                                '"reason": "Implied guaranteed profit.", '
                                '"corrective_action": "Disclose market risk."}]}'
                            )
                        }
                    }
                ]
            }

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, *args, **kwargs):
            return FakeResp()

    monkeypatch.setattr("app.services.llm_verifier.httpx.Client", FakeClient)
    dets = verify_with_llm(segs)
    assert len(dets) == 1
    assert dets[0].category == "Unauthorized Financial Guarantee"
    assert dets[0].highlighted_text == "definitely come out ahead"
    assert dets[0].rule_name.startswith("LLM-SEC-001")
