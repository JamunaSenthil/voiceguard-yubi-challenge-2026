"""Module 6: Explainable AI Report Builder."""

from __future__ import annotations

from typing import Any

from app.services.policy_detector import RawDetection
from app.services.risk_classifier import RiskAssessment, compute_detection_fingerprint


def build_explainable_violation_records(
    assessment: RiskAssessment,
) -> list[dict[str, Any]]:
    """Transform deduplicated detections into rich explainable violation payloads."""
    records: list[dict[str, Any]] = []
    for det in assessment.deduplicated_detections:
        statement = det.original_statement
        start = max(0, min(det.span_start, len(statement)))
        end = max(start, min(det.span_end, len(statement)))
        highlighted = det.highlighted_text or statement[start:end] or statement

        records.append(
            {
                "fingerprint": compute_detection_fingerprint(det),
                "source_engine": det.source_engine,
                "category": det.category,
                "rule_id": det.rule_id,
                "rule_name": det.rule_name,
                "severity": det.severity,
                "confidence": round(float(det.confidence), 3),
                "original_statement": statement,
                "highlighted_text": highlighted,
                "span_start": start,
                "span_end": end,
                "reason": det.reason,
                "corrective_action": det.corrective_action,
                "is_pii": det.is_pii,
                "pii_type": det.pii_type,
                "masked_evidence": det.masked_evidence,
            }
        )
    return records
