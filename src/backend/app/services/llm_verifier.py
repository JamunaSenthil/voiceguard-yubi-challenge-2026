"""Optional LLM Secondary Policy Verifier (OpenAI-compatible REST integration)."""

from __future__ import annotations

import json
import logging
from typing import Any

import httpx

from app.config import settings
from app.services.policy_detector import RawDetection
from app.services.transcription import ParsedSegment

logger = logging.getLogger(__name__)

_VALID_CATEGORIES = {
    "Unauthorized Financial Guarantee",
    "Misleading Customer Information",
    "False Promise",
    "Prohibited Statement",
    "Inappropriate Recommendation",
    "Missing Mandatory Disclosure",
}
_VALID_SEVERITIES = {"Critical", "High", "Medium", "Low"}


def verify_with_llm(segments: list[ParsedSegment]) -> list[RawDetection]:
    """Run optional LLM-based secondary policy verification when OPENAI_API_KEY is configured."""
    if not settings.openai_api_key:
        return []

    agent_segments = [s for s in segments if s.speaker == "Agent" and s.text.strip()]
    if not agent_segments:
        return []

    formatted = "\n".join(f"[{s.segment_index}] {s.text}" for s in agent_segments)
    seg_lookup = {s.segment_index: s for s in agent_segments}

    system_prompt = (
        "You are an AI voice-agent compliance auditor. Inspect the numbered Agent utterances and "
        "return JSON {\"violations\": [...]} for any policy violation in these categories: "
        + ", ".join(sorted(_VALID_CATEGORIES))
        + ". Each item must include: segment_index (int), category (str), severity "
        "(Critical|High|Medium|Low), confidence (float 0.5-1.0), highlighted_text (exact quote), "
        "reason (str), corrective_action (str). Return {\"violations\": []} if compliant."
    )

    try:
        with httpx.Client(timeout=8.0) as client:
            resp = client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {settings.openai_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": settings.openai_model,
                    "temperature": 0.0,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": formatted},
                    ],
                },
            )
            resp.raise_for_status()
            payload: dict[str, Any] = resp.json()
            content = payload["choices"][0]["message"]["content"]
            parsed = json.loads(content)
    except Exception as exc:
        logger.warning("Optional LLM verifier skipped due to error: %s", exc)
        return []

    detections: list[RawDetection] = []
    for item in parsed.get("violations", []):
        if not isinstance(item, dict):
            continue
        seg_idx = item.get("segment_index")
        seg = seg_lookup.get(seg_idx) if isinstance(seg_idx, int) else None
        if seg is None:
            continue

        category = str(item.get("category", "")).strip()
        if category not in _VALID_CATEGORIES:
            category = "Prohibited Statement"

        severity = str(item.get("severity", "High")).strip().title()
        if severity not in _VALID_SEVERITIES:
            severity = "High"

        try:
            confidence = max(0.5, min(0.99, float(item.get("confidence", 0.78))))
        except (TypeError, ValueError):
            confidence = 0.78

        quote = str(item.get("highlighted_text") or seg.text).strip()
        span_start = seg.text.find(quote)
        if span_start == -1:
            quote = seg.text
            span_start = 0
        span_end = span_start + len(quote)

        detections.append(
            RawDetection(
                source_engine="policy",
                category=category,
                rule_name=f"LLM-SEC-001: {category}",
                severity=severity,
                confidence=round(confidence, 2),
                segment_index=seg.segment_index,
                original_statement=seg.text,
                highlighted_text=quote,
                span_start=span_start,
                span_end=span_end,
                reason=str(item.get("reason") or "Flagged by optional LLM secondary policy verifier."),
                corrective_action=str(
                    item.get("corrective_action") or "Review utterance and align with compliance policy."
                ),
            )
        )

    return detections
