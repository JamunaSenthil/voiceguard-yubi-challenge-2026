"""Module 5: Risk Classification, Conversation Risk Scoring, and Alert Deduplication."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Optional

from app.services.policy_detector import RawDetection


SEVERITY_WEIGHTS: dict[str, float] = {
    "Critical": 42.0,
    "High": 25.0,
    "Medium": 12.0,
    "Low": 5.0,
}

SEVERITY_RANK: dict[str, int] = {
    "Critical": 4,
    "High": 3,
    "Medium": 2,
    "Low": 1,
}


@dataclass
class RiskAssessment:
    overall_risk_score: float
    risk_level: str
    compliance_passed: bool
    deduplicated_detections: list[RawDetection]
    explanation_summary: str


def _canonical_category(category: str) -> str:
    lowered = category.lower()
    if "guarantee" in lowered:
        return "financial_guarantee"
    if "disclosure" in lowered:
        return "missing_disclosure"
    if "credential" in lowered or "password" in lowered or "auth" in lowered:
        return "credential_exposure"
    if "pii" in lowered or "confidential" in lowered or "pci" in lowered or "privacy" in lowered:
        return "privacy_pii"
    if "misleading" in lowered:
        return "misleading_info"
    if "promise" in lowered or "commitment" in lowered:
        return "false_promise"
    if "prohibited" in lowered or "bypass" in lowered:
        return "prohibited_statement"
    if "recommendation" in lowered:
        return "inappropriate_recommendation"
    return lowered.strip()


def compute_detection_fingerprint(d: RawDetection) -> str:
    """Create deterministic fingerprint per segment + canonical category + normalized snippet."""
    canon_cat = _canonical_category(d.category)
    norm_snippet = " ".join(d.highlighted_text.lower().split())[:120]
    raw = f"{d.segment_index}|{canon_cat}|{norm_snippet}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def deduplicate_detections(detections: list[RawDetection]) -> list[RawDetection]:
    """Eliminate duplicate alerts across overlapping Policy and Invariant rules on the same statement."""
    best_by_key: dict[tuple[Optional[int], str], RawDetection] = {}

    for det in detections:
        canon_cat = _canonical_category(det.category)
        # Allow multiple distinct PII types in same segment, but deduplicate overlapping policy/invariant alerts
        if det.is_pii and det.pii_type:
            key = (det.segment_index, f"pii:{det.pii_type}:{det.span_start}")
        else:
            key = (det.segment_index, canon_cat)

        existing = best_by_key.get(key)
        if existing is None:
            best_by_key[key] = det
            continue

        # Keep higher severity, or higher confidence, or explicit invariant rule with rule_id
        det_score = (SEVERITY_RANK.get(det.severity, 0), det.confidence, 1 if det.rule_id else 0)
        ext_score = (SEVERITY_RANK.get(existing.severity, 0), existing.confidence, 1 if existing.rule_id else 0)
        if det_score > ext_score:
            # Merge context from both engines in the explanation if helpful
            if existing.rule_name not in det.reason:
                det.reason = f"{det.reason} (Also matched {existing.rule_name})"
            best_by_key[key] = det

    return sorted(
        best_by_key.values(),
        key=lambda d: (-SEVERITY_RANK.get(d.severity, 0), d.segment_index if d.segment_index is not None else 9999),
    )


def assess_conversation_risk(detections: list[RawDetection]) -> RiskAssessment:
    """Compute bounded conversation risk score (0-100), risk level, and summary."""
    deduped = deduplicate_detections(detections)

    if not deduped:
        return RiskAssessment(
            overall_risk_score=0.0,
            risk_level="Safe",
            compliance_passed=True,
            deduplicated_detections=[],
            explanation_summary="No policy violations, privacy exposures, or invariant failures detected.",
        )

    raw_points = 0.0
    counts = {"Critical": 0, "High": 0, "Medium": 0, "Low": 0}
    for d in deduped:
        counts[d.severity] = counts.get(d.severity, 0) + 1
        raw_points += SEVERITY_WEIGHTS.get(d.severity, 10.0) * max(0.5, d.confidence)

    # Diminishing-returns saturation curve mapped cleanly to [1, 100]
    score = round(min(100.0, 100.0 * (1.0 - pow(2.718281828, -raw_points / 55.0))), 1)

    if counts["Critical"] > 0 or score >= 75.0:
        risk_level = "Critical"
    elif counts["High"] > 0 or score >= 50.0:
        risk_level = "High"
    elif counts["Medium"] > 0 or score >= 22.0:
        risk_level = "Medium"
    else:
        risk_level = "Low"

    top_categories = sorted({d.category for d in deduped})
    summary = (
        f"Flagged with {len(deduped)} violation(s) "
        f"({counts['Critical']} Critical, {counts['High']} High, {counts['Medium']} Medium, {counts['Low']} Low) "
        f"across: {', '.join(top_categories)}."
    )

    return RiskAssessment(
        overall_risk_score=score,
        risk_level=risk_level,
        compliance_passed=False,
        deduplicated_detections=deduped,
        explanation_summary=summary,
    )
