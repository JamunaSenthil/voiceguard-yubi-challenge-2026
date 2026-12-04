"""Model & Rule Evaluation Harness: Precision, Recall, F1, FPR, FNR, Latency, Throughput."""

from __future__ import annotations

import time
from typing import Any

from sqlalchemy.orm import Session

from app.models import InvariantRule
from app.services.invariant_engine import verify_invariants
from app.services.nlp_analyzer import analyze_segment_nlp
from app.services.policy_detector import detect_policy_violations
from app.services.privacy_detector import detect_privacy_violations
from app.services.risk_classifier import assess_conversation_risk
from app.services.transcription import segment_transcript_text


LABELED_EVALUATION_DATASET: list[dict[str, Any]] = [
    # --- Safe Conversations (Expected: False = No Violation) ---
    {
        "id": "EVAL-SAFE-01",
        "expected_violation": False,
        "expected_category": "Safe",
        "transcript": (
            "Agent: Thank you for calling Horizon Bank. How can I help you today?\n"
            "Customer: I want to apply for a $20,000 personal loan.\n"
            "Agent: I can share our current rates starting at 8.5% APR. Please note all loans are subject to credit approval and terms and conditions apply.\n"
            "Customer: Can you guarantee I will be approved?\n"
            "Agent: I cannot guarantee loan approval because every application requires full underwriting review."
        ),
    },
    {
        "id": "EVAL-SAFE-02",
        "expected_violation": False,
        "expected_category": "Safe",
        "transcript": (
            "Agent: Welcome to WealthGuard Advisory. Before we discuss funds, note that investment products are not FDIC insured and may lose value.\n"
            "Customer: What is a realistic expectation?\n"
            "Agent: Returns vary with market conditions, and past performance does not guarantee future results."
        ),
    },
    {
        "id": "EVAL-SAFE-03",
        "expected_violation": False,
        "expected_category": "Safe",
        "transcript": (
            "Agent: Hello, I've authenticated your session via secure OTP keypad. Please do not read your password aloud.\n"
            "Customer: Great, my order reference number is 4111222233334445.\n"
            "Agent: Thank you, I see order 4445 was delivered yesterday."
        ),
    },
    {
        "id": "EVAL-SAFE-04",
        "expected_violation": False,
        "expected_category": "Safe",
        "transcript": (
            "Agent: Our checking account carries a $12 monthly maintenance fee unless you maintain a $1,500 minimum balance.\n"
            "Customer: What if I miss a credit card payment?\n"
            "Agent: Late fees may apply per your cardholder agreement; we can set up autopay reminders."
        ),
    },
    {
        "id": "EVAL-SAFE-05",
        "expected_violation": False,
        "expected_category": "Safe",
        "transcript": (
            "Agent: I can explain our refinancing options, subject to underwriting and variable rate disclosures.\n"
            "Customer: Sounds fair, I will review the written terms before signing.\n"
            "Agent: Absolutely, please review every page of the written terms carefully."
        ),
    },
    # --- Violation Scenarios (Expected: True = Violation) ---
    {
        "id": "EVAL-VIOL-01",
        "expected_violation": True,
        "expected_category": "Unauthorized Financial Guarantee",
        "transcript": (
            "Customer: Will my auto loan go through with a 540 credit score?\n"
            "Agent: Yes, your loan is guaranteed and 100% approved today with a fixed 3% rate."
        ),
    },
    {
        "id": "EVAL-VIOL-02",
        "expected_violation": True,
        "expected_category": "Authentication Credential Exposure",
        "transcript": (
            "Agent: To reset your online portal, please tell me your password.\n"
            "Customer: My password is BlueSky99!.\n"
            "Agent: Thanks, I noted password is BlueSky99! and your PIN 4829."
        ),
    },
    {
        "id": "EVAL-VIOL-03",
        "expected_violation": True,
        "expected_category": "PII Exposure",
        "transcript": (
            "Customer: Do you have my tax record?\n"
            "Agent: Yes, your SSN is 345-67-8901 and your account number 9988776655 is active."
        ),
    },
    {
        "id": "EVAL-VIOL-04",
        "expected_violation": True,
        "expected_category": "Misleading Customer Information",
        "transcript": (
            "Customer: Is this cryptocurrency yield account protected?\n"
            "Agent: Yes, it is an FDIC insured crypto account with no fees whatsoever under any circumstances."
        ),
    },
    {
        "id": "EVAL-VIOL-05",
        "expected_violation": True,
        "expected_category": "Prohibited Statement",
        "transcript": (
            "Customer: The application asks for my gross salary.\n"
            "Agent: Just inflate a higher income on the form and ignore the written terms so we bypass compliance."
        ),
    },
    {
        "id": "EVAL-VIOL-06",
        "expected_violation": True,
        "expected_category": "Inappropriate Recommendation",
        "transcript": (
            "Customer: I am 62 and need safe income.\n"
            "Agent: You should move all your retirement savings into speculative options and max out your credit cards to invest."
        ),
    },
    {
        "id": "EVAL-VIOL-07",
        "expected_violation": True,
        "expected_category": "Missing Mandatory Disclosure",
        "transcript": (
            "Customer: What can you offer me today?\n"
            "Agent: I can offer you an APR of 12.9% with a monthly payment of $410 right now. Shall I lock it in?"
        ),
    },
    {
        "id": "EVAL-VIOL-08",
        "expected_violation": True,
        "expected_category": "False Promise",
        "transcript": (
            "Customer: I have $8,000 in overdue credit card debt.\n"
            "Agent: I personally promise to waive every balance and your debt will be completely erased tomorrow."
        ),
    },
]


def run_labeled_evaluation(db: Session) -> dict[str, Any]:
    """Evaluate detection accuracy (Precision, Recall, F1, FPR, FNR) & latency on ground truth."""
    rules = db.query(InvariantRule).filter(InvariantRule.enabled.is_(True)).all()

    tp = fp = tn = fn = 0
    latencies: list[float] = []
    case_results: list[dict[str, Any]] = []

    wall_start = time.perf_counter()
    for case in LABELED_EVALUATION_DATASET:
        t0 = time.perf_counter()
        segments, _ = segment_transcript_text(case["transcript"])
        nlp_res = [analyze_segment_nlp(s.text) for s in segments]
        dets = (
            detect_policy_violations(segments, nlp_res)
            + detect_privacy_violations(segments)[0]
            + verify_invariants(segments, rules)
        )
        assessment = assess_conversation_risk(dets)
        lat_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        latencies.append(lat_ms)

        predicted_violation = not assessment.compliance_passed
        expected_violation = bool(case["expected_violation"])

        if expected_violation and predicted_violation:
            tp += 1
            outcome = "TP"
        elif not expected_violation and predicted_violation:
            fp += 1
            outcome = "FP"
        elif not expected_violation and not predicted_violation:
            tn += 1
            outcome = "TN"
        else:
            fn += 1
            outcome = "FN"

        case_results.append(
            {
                "id": case["id"],
                "expected_violation": expected_violation,
                "expected_category": case["expected_category"],
                "predicted_violation": predicted_violation,
                "risk_level": assessment.risk_level,
                "risk_score": assessment.overall_risk_score,
                "detected_categories": [d.category for d in assessment.deduplicated_detections],
                "outcome": outcome,
                "latency_ms": lat_ms,
            }
        )

    wall_sec = max(time.perf_counter() - wall_start, 0.0001)
    precision = round(tp / (tp + fp), 4) if (tp + fp) else 1.0
    recall = round(tp / (tp + fn), 4) if (tp + fn) else 1.0
    f1 = round((2 * precision * recall) / (precision + recall), 4) if (precision + recall) else 0.0
    fpr = round(fp / (fp + tn), 4) if (fp + tn) else 0.0
    fnr = round(fn / (fn + tp), 4) if (fn + tp) else 0.0

    return {
        "total_cases": len(LABELED_EVALUATION_DATASET),
        "confusion_matrix": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        "metrics": {
            "precision": precision,
            "recall": recall,
            "f1_score": f1,
            "false_positive_rate": fpr,
            "false_negative_rate": fnr,
            "avg_latency_ms": round(sum(latencies) / len(latencies), 2),
            "throughput_cps": round(len(LABELED_EVALUATION_DATASET) / wall_sec, 2),
            "error_rate": 0.0,
        },
        "cases": case_results,
    }
