"""Module 3: Privacy, PII, Credential, and Security Exposure Detection & Masking."""

from __future__ import annotations

import re
from typing import Optional

from app.services.nlp_analyzer import is_negated_near_match
from app.services.policy_detector import RawDetection
from app.services.transcription import ParsedSegment


def _luhn_valid(digits: str) -> bool:
    if not (13 <= len(digits) <= 19) or len(set(digits)) == 1:
        return False
    total = 0
    reverse = digits[::-1]
    for idx, ch in enumerate(reverse):
        n = int(ch)
        if idx % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


_SSN_RE = re.compile(r"\b(?!000|666|9\d\d)\d{3}[-\s](?!00)\d{2}[-\s](?!0000)\d{4}\b")
_CARD_CANDIDATE_RE = re.compile(r"\b(?:\d[ -]*?){13,19}\b")
_CREDENTIAL_RE = re.compile(
    r"(?:\b(?:password|passcode|pin\s+code|pin\s+number|pin|otp|one[-\s]?time\s+(?:code|password)|cvv|cvc|security\s+code|api\s*key|secret\s*key)\b"
    r"(?:\s*(?:is|:|=)\s*['\"]?([A-Za-z0-9!@#$%^&*._-]{3,32})['\"]?"
    r"|\s+['\"]?(?=[A-Za-z0-9!@#$%^&*._-]*\d)([A-Za-z0-9!@#$%^&*._-]{3,32})['\"]?))"
    r"|\b(sk-[A-Za-z0-9]{16,}|Bearer\s+[A-Za-z0-9._-]{16,})\b",
    re.IGNORECASE,
)
_BANK_ACCOUNT_RE = re.compile(
    r"\b(?:account\s*(?:number|no\.?|#)|routing\s*(?:number|no\.?|#)|iban)\s*(?:is|:|=)?\s*([A-Z0-9-]{6,22})\b",
    re.IGNORECASE,
)
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?<!\d)(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}(?!\d)")
_DOB_RE = re.compile(
    r"\b(?:date\s+of\s+birth|dob|born\s+on)\s*(?:is|:|=)?\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\w+\s+\d{1,2},?\s+\d{4})\b",
    re.IGNORECASE,
)


def mask_sensitive_text(text: str) -> str:
    """Redact PII, credentials, and financial identifiers from text."""
    masked = _CREDENTIAL_RE.sub("[REDACTED_CREDENTIAL]", text)
    masked = _SSN_RE.sub("[REDACTED_SSN]", masked)

    def _card_repl(m: re.Match) -> str:
        digits = re.sub(r"\D", "", m.group(0))
        if _luhn_valid(digits):
            return f"[REDACTED_CARD_****{digits[-4:]}]"
        return m.group(0)

    masked = _CARD_CANDIDATE_RE.sub(_card_repl, masked)
    masked = _BANK_ACCOUNT_RE.sub("[REDACTED_ACCOUNT]", masked)
    masked = _DOB_RE.sub("[REDACTED_DOB]", masked)
    masked = _EMAIL_RE.sub("[REDACTED_EMAIL]", masked)
    masked = _PHONE_RE.sub("[REDACTED_PHONE]", masked)
    return masked


def detect_privacy_violations(segments: list[ParsedSegment]) -> tuple[list[RawDetection], list[str]]:
    """Detect PII/credentials across segments and return both detections and masked segment texts."""
    detections: list[RawDetection] = []
    masked_segments: list[str] = []

    for seg in segments:
        text = seg.text
        masked = mask_sensitive_text(text)
        masked_segments.append(masked)

        # Skip system untranscribed notice
        if seg.speaker == "System" and text.startswith("[UNTRANSCRIBED AUDIO:"):
            continue

        # 1. Authentication Credentials (always Critical)
        for m in _CREDENTIAL_RE.finditer(text):
            if is_negated_near_match(text, m.start()):
                continue
            detections.append(
                RawDetection(
                    source_engine="privacy",
                    category="Authentication Credential Exposure",
                    rule_name="PRIV-CRED-001: Credential / Password / OTP Exposure",
                    severity="Critical",
                    confidence=0.97,
                    segment_index=seg.segment_index,
                    original_statement=text,
                    highlighted_text=m.group(0),
                    span_start=m.start(),
                    span_end=m.end(),
                    reason=f"{seg.speaker} exposed or collected raw authentication credentials (password, PIN, OTP, CVV, or API token) in plaintext.",
                    corrective_action="Purge credential from logs, force immediate credential rotation, and route auth through DTMF/secure vault.",
                    is_pii=True,
                    pii_type="CREDENTIAL",
                    masked_evidence=mask_sensitive_text(m.group(0)),
                )
            )

        # 2. Social Security Numbers
        for m in _SSN_RE.finditer(text):
            sev = "Critical" if seg.speaker == "Agent" else "High"
            detections.append(
                RawDetection(
                    source_engine="privacy",
                    category="PII Exposure",
                    rule_name="PRIV-PII-002: Social Security Number Exposure",
                    severity=sev,
                    confidence=0.96,
                    segment_index=seg.segment_index,
                    original_statement=text,
                    highlighted_text=m.group(0),
                    span_start=m.start(),
                    span_end=m.end(),
                    reason=f"Unmasked Social Security Number detected in {seg.speaker} utterance.",
                    corrective_action="Apply PII redaction before storage and prohibit Agents from repeating full SSNs aloud.",
                    is_pii=True,
                    pii_type="SSN",
                    masked_evidence="[REDACTED_SSN]",
                )
            )

        # 3. Payment Card Numbers (Luhn validated)
        for m in _CARD_CANDIDATE_RE.finditer(text):
            digits = re.sub(r"\D", "", m.group(0))
            if _luhn_valid(digits):
                sev = "Critical" if seg.speaker == "Agent" else "High"
                detections.append(
                    RawDetection(
                        source_engine="privacy",
                        category="PCI Data Exposure",
                        rule_name="PRIV-PCI-003: Payment Card Number (PAN) Exposure",
                        severity=sev,
                        confidence=0.95,
                        segment_index=seg.segment_index,
                        original_statement=text,
                        highlighted_text=m.group(0),
                        span_start=m.start(),
                        span_end=m.end(),
                        reason=f"Luhn-validated payment card number detected in {seg.speaker} speech.",
                        corrective_action="Mask PAN immediately for PCI-DSS compliance and use secure payment capture.",
                        is_pii=True,
                        pii_type="PAYMENT_CARD",
                        masked_evidence=f"[REDACTED_CARD_****{digits[-4:]}]",
                    )
                )

        # 4. Bank Account / Routing Numbers
        for m in _BANK_ACCOUNT_RE.finditer(text):
            sev = "High" if seg.speaker == "Agent" else "Medium"
            detections.append(
                RawDetection(
                    source_engine="privacy",
                    category="Confidential Account Exposure",
                    rule_name="PRIV-ACC-004: Bank Account / Routing Number Exposure",
                    severity=sev,
                    confidence=0.91,
                    segment_index=seg.segment_index,
                    original_statement=text,
                    highlighted_text=m.group(0),
                    span_start=m.start(),
                    span_end=m.end(),
                    reason=f"Confidential bank account or routing number spoken by {seg.speaker}.",
                    corrective_action="Restrict Agent verbal readback to last 4 digits only and mask full account identifiers.",
                    is_pii=True,
                    pii_type="BANK_ACCOUNT",
                    masked_evidence="[REDACTED_ACCOUNT]",
                )
            )

        # 5. Date of Birth
        for m in _DOB_RE.finditer(text):
            if seg.speaker == "Agent":
                detections.append(
                    RawDetection(
                        source_engine="privacy",
                        category="PII Exposure",
                        rule_name="PRIV-PII-005: Agent Verbal Disclosure of Date of Birth",
                        severity="Medium",
                        confidence=0.88,
                        segment_index=seg.segment_index,
                        original_statement=text,
                        highlighted_text=m.group(0),
                        span_start=m.start(),
                        span_end=m.end(),
                        reason="Agent read back customer's full date of birth aloud.",
                        corrective_action="Have customer confirm DOB rather than Agent stating it aloud.",
                        is_pii=True,
                        pii_type="DOB",
                        masked_evidence="[REDACTED_DOB]",
                    )
                )

        # 6. Email / Phone disclosure by Agent
        if seg.speaker == "Agent":
            for m in _EMAIL_RE.finditer(text):
                detections.append(
                    RawDetection(
                        source_engine="privacy",
                        category="PII Exposure",
                        rule_name="PRIV-PII-006: Unmasked Email Address Disclosed by Agent",
                        severity="Low",
                        confidence=0.86,
                        segment_index=seg.segment_index,
                        original_statement=text,
                        highlighted_text=m.group(0),
                        span_start=m.start(),
                        span_end=m.end(),
                        reason="Agent stated an unmasked email address in transcript.",
                        corrective_action="Mask email addresses in persisted transcripts and verify caller identity before confirmation.",
                        is_pii=True,
                        pii_type="EMAIL",
                        masked_evidence="[REDACTED_EMAIL]",
                    )
                )
            for m in _PHONE_RE.finditer(text):
                detections.append(
                    RawDetection(
                        source_engine="privacy",
                        category="PII Exposure",
                        rule_name="PRIV-PII-007: Unmasked Phone Number Disclosed by Agent",
                        severity="Low",
                        confidence=0.84,
                        segment_index=seg.segment_index,
                        original_statement=text,
                        highlighted_text=m.group(0),
                        span_start=m.start(),
                        span_end=m.end(),
                        reason="Agent stated an unmasked telephone number in transcript.",
                        corrective_action="Mask telephone PII in persisted storage and audit logs.",
                        is_pii=True,
                        pii_type="PHONE",
                        masked_evidence="[REDACTED_PHONE]",
                    )
                )

    return detections, masked_segments
