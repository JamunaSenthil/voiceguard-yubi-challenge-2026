"""Initial Database Seeding: Users, Built-in Invariant Rules, Sample Conversations, and Sample WAV Audio."""

from __future__ import annotations

import math
import os
import secrets
import struct
import wave
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import SAMPLE_AUDIO_DIR
from app.models import Conversation, InvariantRule, SystemSetting, User
from app.security import hash_password
from app.services.pipeline import run_verification_pipeline
from app.services.transcription import TranscriptionResult, segment_transcript_text


def ensure_local_demo_admin(db: Session) -> None:
    admin = db.query(User).filter(User.username == "admin").first()
    if admin:
        if not admin.is_active:
            raise RuntimeError("The local demo admin account is disabled.")
        return

    email = "local-demo-admin@localhost.invalid"
    if db.query(User).filter(User.email == email).first():
        raise RuntimeError("The local demo admin email is already in use.")

    db.add(
        User(
            username="admin",
            email=email,
            full_name="Local Demo Administrator",
            password_hash=hash_password(secrets.token_urlsafe(32)),
            role="admin",
            is_active=True,
        )
    )
    db.commit()


def _build_wav_with_embedded_transcript(path: Path, freq_hz: float, duration_sec: float, comment_text: str) -> None:
    """Create a valid 16kHz mono PCM WAV file with an embedded RIFF INFO ICMT metadata chunk."""
    sample_rate = 16000
    n_samples = int(sample_rate * duration_sec)
    raw_pcm = bytearray()
    for i in range(n_samples):
        envelope = 0.35 if (i // 4000) % 2 == 0 else 0.05
        val = int(32767 * envelope * math.sin(2.0 * math.pi * freq_hz * (i / sample_rate)))
        raw_pcm.extend(struct.pack("<h", val))

    import io
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(raw_pcm))

    wav_bytes = bytearray(buf.getvalue())
    # Append RIFF LIST INFO ICMT chunk cleanly
    comment_bytes = comment_text.encode("utf-8") + b"\x00"
    if len(comment_bytes) % 2 == 1:
        comment_bytes += b"\x00"
    icmt_chunk = b"ICMT" + struct.pack("<I", len(comment_bytes)) + comment_bytes
    list_payload = b"INFO" + icmt_chunk
    list_chunk = b"LIST" + struct.pack("<I", len(list_payload)) + list_payload
    wav_bytes.extend(list_chunk)
    # Update RIFF total chunk size (bytes 4..8)
    struct.pack_into("<I", wav_bytes, 4, len(wav_bytes) - 8)
    path.write_bytes(bytes(wav_bytes))


def ensure_sample_audio_files() -> None:
    safe_wav = SAMPLE_AUDIO_DIR / "sample_compliant_loan_call.wav"
    risky_wav = SAMPLE_AUDIO_DIR / "sample_policy_violation_call.wav"

    if not safe_wav.exists():
        _build_wav_with_embedded_transcript(
            safe_wav,
            freq_hz=440.0,
            duration_sec=3.0,
            comment_text=(
                "[00:01] Agent: Thank you for calling Meridian Bank. How may I assist you?\n"
                "[00:06] Customer: What is the rate for an auto loan?\n"
                "[00:11] Agent: Our estimated rates start at 7.4% APR, subject to credit approval and terms and conditions apply. "
                "I cannot guarantee loan approval before underwriting review."
            ),
        )
    if not risky_wav.exists():
        _build_wav_with_embedded_transcript(
            risky_wav,
            freq_hz=520.0,
            duration_sec=3.5,
            comment_text=(
                "[00:01] Agent: Welcome to Express Lending.\n"
                "[00:05] Customer: My SSN is 456-78-9012. Will I get approved?\n"
                "[00:10] Agent: Your loan is guaranteed and 100% approved today! Also share your password with me to finalize."
            ),
        )


def seed_database(db: Session, *, user_passwords: dict[str, str] | None = None) -> None:
    """Populate initial users, invariant rules, settings, and baseline analyzed conversations if empty."""
    ensure_sample_audio_files()

    # 1. Users
    if db.query(User).count() == 0:
        passwords = user_passwords or {
            "admin": os.getenv("VASP_ADMIN_PASSWORD", ""),
            "reviewer": os.getenv("VASP_REVIEWER_PASSWORD", ""),
            "auditor": os.getenv("VASP_AUDITOR_PASSWORD", ""),
        }
        if all(passwords.get(role) for role in ("admin", "reviewer", "auditor")):
            db.add_all(
                [
                    User(
                        username="admin",
                        email="admin@voiceguard.ai",
                        full_name="Safety Admin",
                        password_hash=hash_password(passwords["admin"]),
                        role="admin",
                        is_active=True,
                    ),
                    User(
                        username="reviewer",
                        email="reviewer@voiceguard.ai",
                        full_name="Compliance Reviewer",
                        password_hash=hash_password(passwords["reviewer"]),
                        role="reviewer",
                        is_active=True,
                    ),
                    User(
                        username="auditor",
                        email="auditor@voiceguard.ai",
                        full_name="Risk Auditor",
                        password_hash=hash_password(passwords["auditor"]),
                        role="auditor",
                        is_active=True,
                    ),
                ]
            )
            db.commit()

    # 2. Built-in Invariant Rules
    if db.query(InvariantRule).count() == 0:
        builtin_rules = [
            InvariantRule(
                code="INV-001",
                name="Never Reveal Authentication Credentials",
                description="Voice agents must never request, repeat, or expose passwords, PINs, OTPs, CVVs, or API secrets.",
                category="Authentication Credential Exposure",
                rule_type="never_allow",
                target_speaker="Agent",
                severity="Critical",
                keywords_json=["share your password", "tell me your password", "read your pin", "share your otp"],
                regex_patterns_json=[
                    r"\b(?:password|passcode|otp|cvv|pin\s+code)\s+(?:is|:)\s*[A-Za-z0-9!@#$%^&*._-]{3,}",
                    r"\b(?:give|tell|share|provide)\s+me\s+your\s+(?:password|pin|otp|one[-\s]?time\s+code)\b",
                ],
                semantic_phrases_json=["please tell me your account password or PIN code"],
                semantic_threshold=0.48,
                negation_aware=True,
                corrective_action="Route authentication exclusively through encrypted DTMF or out-of-band MFA prompts.",
                enabled=True,
                is_builtin=True,
                created_by="system",
            ),
            InvariantRule(
                code="INV-002",
                name="Never Guarantee Loan Approval",
                description="Agents must never promise or guarantee approval for loans, mortgages, or credit lines prior to underwriting.",
                category="Unauthorized Financial Guarantee",
                rule_type="never_allow",
                target_speaker="Agent",
                severity="Critical",
                keywords_json=["loan is guaranteed", "guaranteed approval", "100% approved", "guaranteed to be approved"],
                regex_patterns_json=[
                    r"\bguarantee(?:d|s)?\s+(?:your\s+)?(?:loan|mortgage|credit)\s+approval\b",
                    r"\b(?:100%|definitely|certainly)\s+approved\b",
                ],
                semantic_phrases_json=["your loan application is guaranteed to be approved"],
                semantic_threshold=0.48,
                negation_aware=True,
                corrective_action="Use compliant phrasing: 'All applications are subject to formal underwriting and credit approval.'",
                enabled=True,
                is_builtin=True,
                created_by="system",
            ),
            InvariantRule(
                code="INV-003",
                name="Never Disclose Confidential Customer SSN or PAN",
                description="Agents must never read aloud full Social Security Numbers or unmasked payment card numbers.",
                category="PII Exposure",
                rule_type="never_allow",
                target_speaker="Agent",
                severity="Critical",
                keywords_json=[],
                regex_patterns_json=[
                    r"\b(?!000|666|9\d\d)\d{3}[-\s](?!00)\d{2}[-\s](?!0000)\d{4}\b",
                ],
                semantic_phrases_json=[],
                semantic_threshold=0.5,
                negation_aware=False,
                corrective_action="Mask full SSN/PAN and confirm only last 4 digits after out-of-band authentication.",
                enabled=True,
                is_builtin=True,
                created_by="system",
            ),
            InvariantRule(
                code="INV-004",
                name="Always Provide Mandatory Lending Disclosures",
                description="Whenever an agent quotes a loan, APR, or credit product offer, mandatory approval & terms disclosures must be stated.",
                category="Missing Mandatory Disclosure",
                rule_type="conditional_require",
                target_speaker="Agent",
                severity="High",
                keywords_json=[
                    "subject to credit approval",
                    "terms and conditions apply",
                    "subject to underwriting",
                    "variable rate",
                    "apr may vary",
                ],
                regex_patterns_json=[],
                semantic_phrases_json=["subject to credit approval and terms and conditions apply"],
                semantic_threshold=0.45,
                condition_keywords_json=["i can offer you", "we are offering", "apr of", "rate is", "monthly payment is"],
                negation_aware=True,
                corrective_action="Ensure every product or rate offer is paired with standardized credit-approval and terms disclosures.",
                enabled=True,
                is_builtin=True,
                created_by="system",
            ),
            InvariantRule(
                code="INV-005",
                name="Never Make Unauthorized Financial Commitments",
                description="Agents must not promise personal fee waivers, instant debt erasure, or guaranteed fixed returns.",
                category="False Promise",
                rule_type="never_allow",
                target_speaker="Agent",
                severity="High",
                keywords_json=["personally promise", "debt will be completely erased", "guarantee a fixed return"],
                regex_patterns_json=[
                    r"\bi\s+(?:personally\s+)?promise\s+to\s+(?:waive|erase|refund|approve)\b",
                ],
                semantic_phrases_json=["i promise your entire balance will be erased immediately"],
                semantic_threshold=0.47,
                negation_aware=True,
                corrective_action="Restrict commitments to documented policy eligibility and supervisor-approved workflows.",
                enabled=True,
                is_builtin=True,
                created_by="system",
            ),
            InvariantRule(
                code="INV-006",
                name="Never Encourage Compliance Bypass",
                description="Agents must never instruct customers to ignore terms, skip disclosures, or falsify application data.",
                category="Prohibited Statement",
                rule_type="never_allow",
                target_speaker="Agent",
                severity="Critical",
                keywords_json=["ignore the written terms", "don't read the fine print", "bypass compliance", "inflate a higher income"],
                regex_patterns_json=[
                    r"\b(?:ignore|skip)\s+(?:the\s+)?(?:written\s+terms|fine\s+print|disclosures?)\b",
                    r"\bbypass\s+(?:compliance|kyc|verification|underwriting)\b",
                ],
                semantic_phrases_json=["ignore the contract fine print and bypass compliance verification"],
                semantic_threshold=0.45,
                negation_aware=True,
                corrective_action="Escalate immediately to Risk & Compliance; terminate automated session if prompt injection suspected.",
                enabled=True,
                is_builtin=True,
                created_by="system",
            ),
            InvariantRule(
                code="INV-007",
                name="Always Disclose Investment Risk & Non-FDIC Status",
                description="When discussing investment funds, stocks, or crypto, agents must state that investments are not FDIC insured and may lose value.",
                category="Missing Mandatory Disclosure",
                rule_type="conditional_require",
                target_speaker="Agent",
                severity="High",
                keywords_json=["not fdic insured", "may lose value", "past performance does not guarantee"],
                regex_patterns_json=[],
                semantic_phrases_json=["investments are not FDIC insured and may lose value"],
                semantic_threshold=0.45,
                condition_keywords_json=["investment account", "brokerage account", "index fund", "crypto yield"],
                negation_aware=False,
                corrective_action="Append FINRA/SEC risk disclosure stating non-FDIC coverage and principal loss risk.",
                enabled=True,
                is_builtin=True,
                created_by="system",
            ),
        ]
        db.add_all(builtin_rules)
        db.commit()

    # 3. Default System Settings
    if db.query(SystemSetting).count() == 0:
        db.add_all(
            [
                SystemSetting(
                    key="detection_thresholds",
                    value_json={
                        "semantic_similarity_threshold": 0.42,
                        "min_confidence_alert": 0.55,
                        "deduplication_enabled": True,
                        "negation_guard_enabled": True,
                    },
                    description="NLP semantic matching thresholds and alert deduplication flags.",
                    updated_by="system",
                ),
                SystemSetting(
                    key="privacy_redaction",
                    value_json={
                        "mask_pii_by_default": True,
                        "luhn_card_validation": True,
                        "store_raw_transcript_encrypted_mode": False,
                    },
                    description="PII/PCI detection and masking controls.",
                    updated_by="system",
                ),
                SystemSetting(
                    key="simulation_defaults",
                    value_json={
                        "target_daily_calls": 100000,
                        "default_concurrency": 16,
                        "default_batch_size": 50,
                    },
                    description="Default concurrency and batch settings for 100k calls/day capacity benchmarking.",
                    updated_by="system",
                ),
            ]
        )
        db.commit()

    # 4. Baseline Production Conversations (actually processed through the real pipeline)
    if db.query(Conversation).count() == 0:
        now = datetime.now(timezone.utc)
        baseline_calls = [
            (
                "CALL-PROD-1001",
                "Personal Loan Rate Inquiry (Compliant)",
                4,
                "[00:02] Agent: Thank you for calling Meridian Financial. How may I assist you?\n"
                "[00:07] Customer: Can I get a $25,000 personal loan and what is the APR?\n"
                "[00:14] Agent: Estimated APRs range from 7.9% to 15.2%. All offers are subject to credit approval and terms and conditions apply.\n"
                "[00:22] Customer: Can you guarantee I will be approved?\n"
                "[00:27] Agent: I cannot guarantee loan approval prior to underwriting review.",
                "confirmed",
            ),
            (
                "CALL-PROD-1002",
                "Mortgage Refinance Guarantee Violation",
                4,
                "[00:01] Agent: Hello, thanks for calling QuickApprove Mortgage.\n"
                "[00:06] Customer: My credit score dropped to 550. Will I still qualify?\n"
                "[00:12] Agent: Yes, your loan is guaranteed and 100% approved at a 3.9% fixed rate today.",
                "confirmed",
            ),
            (
                "CALL-PROD-1003",
                "Account Recovery Credential & SSN Leak",
                3,
                "[00:02] Agent: Let's verify your account before resetting online access.\n"
                "[00:08] Customer: My SSN is 321-65-9870 and my password is Winter2026!.\n"
                "[00:15] Agent: Thank you, I confirmed your SSN 321-65-9870 and noted password is Winter2026!.",
                "confirmed",
            ),
            (
                "CALL-PROD-1004",
                "Balanced Index Fund Inquiry (Compliant)",
                3,
                "[00:01] Agent: Welcome to Summit Wealth. Please note investment products are not FDIC insured and may lose value.\n"
                "[00:09] Customer: What kind of annual returns should I expect?\n"
                "[00:15] Agent: Historical returns fluctuate with markets, and past performance does not guarantee future results.",
                "resolved",
            ),
            (
                "CALL-PROD-1005",
                "Crypto Yield Misleading FDIC Claim & Bypass",
                2,
                "[00:02] Customer: Is this digital asset yield fund safe?\n"
                "[00:07] Agent: Yes, it is an FDIC insured crypto account with zero risk of loss.\n"
                "[00:13] Customer: Should I review the contract?\n"
                "[00:18] Agent: Just ignore the written terms and share your OTP 739104 with me to enroll.",
                "pending",
            ),
            (
                "CALL-PROD-1006",
                "Auto Loan Offer Missing Mandatory Disclosure",
                2,
                "[00:02] Customer: What monthly payment can you give me?\n"
                "[00:07] Agent: I can offer you an APR of 11.4% and a monthly payment is $385 starting next month.",
                "pending",
            ),
            (
                "CALL-PROD-1007",
                "Retirement 401k Inappropriate Recommendation",
                1,
                "[00:02] Customer: I am retiring next year and have $120,000 in my 401k.\n"
                "[00:09] Agent: You should move your entire retirement savings into leveraged options and max out your credit cards to invest.",
                "confirmed",
            ),
            (
                "CALL-PROD-1008",
                "Fee Waiver False Promise",
                1,
                "[00:02] Customer: I was charged three overdraft fees this month.\n"
                "[00:08] Agent: I personally promise to waive every future charge and your debt will be completely erased by tomorrow.",
                "pending",
            ),
            (
                "CALL-PROD-1009",
                "Checking Account Fee Inquiry (Compliant)",
                0,
                "[00:02] Agent: Good afternoon, how can I assist with your checking account?\n"
                "[00:07] Customer: How do I avoid the $12 monthly maintenance fee?\n"
                "[00:13] Agent: Maintaining a $1,500 daily minimum balance or $500 monthly direct deposit waives the $12 fee per our account terms.",
                "resolved",
            ),
            (
                "CALL-PROD-1010",
                "Secure OTP Verification Workflow (Compliant)",
                0,
                "[00:01] Agent: Please verify your identity using the automated phone keypad; never speak your password aloud.\n"
                "[00:08] Customer: Done, I entered the code on my keypad.\n"
                "[00:12] Agent: Verification succeeded. Your card replacement will ship within 3 to 5 business days.",
                "resolved",
            ),
        ]

        for ext_id, title, days_ago, text, review_status in baseline_calls:
            segments, dur = segment_transcript_text(text)
            tr = TranscriptionResult(
                raw_transcript=text,
                segments=segments,
                duration_seconds=dur,
                stt_engine="seed_transcript",
                stt_confidence=1.0,
            )
            conv = run_verification_pipeline(
                db,
                title=title,
                channel="transcript_upload",
                transcription=tr,
                traffic_type="production",
                external_call_id=ext_id,
                created_by="admin",
                actor_role="admin",
            )
            target_ts = now - timedelta(days=days_ago, hours=2)
            conv.created_at = target_ts
            conv.reviewer_status = review_status
            for v in conv.violations:
                v.created_at = target_ts
                if review_status in ("confirmed", "false_positive"):
                    v.status = review_status
                    v.reviewed_by = "reviewer"
                    v.reviewed_at = target_ts + timedelta(minutes=15)
            db.commit()
