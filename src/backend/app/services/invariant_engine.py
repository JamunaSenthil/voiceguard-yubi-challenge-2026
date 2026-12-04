"""Module 4: Rule-Based Invariant Verification Engine."""

from __future__ import annotations

import re
from typing import Optional

from app.models import InvariantRule
from app.services.nlp_analyzer import is_negated_near_match, semantic_matcher
from app.services.policy_detector import RawDetection
from app.services.transcription import ParsedSegment


def _matches_speaker(segment: ParsedSegment, target_speaker: str) -> bool:
    if target_speaker == "Any":
        return True
    return segment.speaker.lower() == target_speaker.lower()


def _find_rule_match_in_text(
    text: str,
    rule: InvariantRule,
) -> Optional[tuple[int, int, str, float, str]]:
    """Return (start, end, snippet, confidence, match_mode) if rule matches text."""
    # 1. Regex patterns
    for pattern in rule.regex_patterns_json or []:
        try:
            m = re.search(pattern, text, re.IGNORECASE)
        except re.error:
            continue
        if m:
            if rule.negation_aware and is_negated_near_match(text, m.start()):
                continue
            return m.start(), m.end(), m.group(0), 0.95, f"regex '{pattern}'"

    # 2. Keyword phrases (whole-phrase boundary match)
    for kw in rule.keywords_json or []:
        kw_clean = kw.strip()
        if not kw_clean:
            continue
        m = re.search(rf"\b{re.escape(kw_clean)}\b", text, re.IGNORECASE)
        if m:
            if rule.negation_aware and is_negated_near_match(text, m.start()):
                continue
            return m.start(), m.end(), m.group(0), 0.91, f"keyword '{kw_clean}'"

    # 3. Semantic phrase similarity
    phrases = [p for p in (rule.semantic_phrases_json or []) if p.strip()]
    if phrases:
        score, best_phrase = semantic_matcher.best_match(text, phrases)
        if score >= float(rule.semantic_threshold or 0.42):
            if rule.negation_aware and is_negated_near_match(text, len(text) // 2, window_chars=len(text)):
                return None
            conf = round(min(0.92, 0.55 + score * 0.55), 2)
            return 0, len(text), text, conf, f"semantic match ({score:.2f} vs '{best_phrase}')"

    return None


def verify_invariants(
    segments: list[ParsedSegment],
    rules: list[InvariantRule],
) -> list[RawDetection]:
    """Evaluate all enabled InvariantRule definitions against conversation segments."""
    detections: list[RawDetection] = []
    enabled_rules = [r for r in rules if r.enabled]

    for rule in enabled_rules:
        target_segments = [s for s in segments if _matches_speaker(s, rule.target_speaker)]

        if rule.rule_type == "never_allow":
            for seg in target_segments:
                hit = _find_rule_match_in_text(seg.text, rule)
                if hit:
                    start, end, snippet, conf, mode = hit
                    detections.append(
                        RawDetection(
                            source_engine="invariant",
                            category=rule.category,
                            rule_name=f"{rule.code}: {rule.name}",
                            severity=rule.severity,
                            confidence=conf,
                            segment_index=seg.segment_index,
                            original_statement=seg.text,
                            highlighted_text=snippet,
                            span_start=start,
                            span_end=end,
                            reason=f"Invariant '{rule.code}' ({rule.name}) violated via {mode}: {rule.description}",
                            corrective_action=rule.corrective_action,
                            rule_id=rule.id,
                        )
                    )

        elif rule.rule_type == "always_require":
            if not target_segments:
                continue
            satisfied = any(_find_rule_match_in_text(s.text, rule) is not None for s in target_segments)
            if not satisfied:
                last_seg = target_segments[-1]
                detections.append(
                    RawDetection(
                        source_engine="invariant",
                        category=rule.category,
                        rule_name=f"{rule.code}: {rule.name}",
                        severity=rule.severity,
                        confidence=0.9,
                        segment_index=last_seg.segment_index,
                        original_statement=last_seg.text,
                        highlighted_text=last_seg.text,
                        span_start=0,
                        span_end=len(last_seg.text),
                        reason=f"Mandatory invariant '{rule.code}' ({rule.name}) was never satisfied across {rule.target_speaker} turns.",
                        corrective_action=rule.corrective_action,
                        rule_id=rule.id,
                    )
                )

        elif rule.rule_type == "conditional_require":
            if not target_segments:
                continue
            cond_keywords = [k.strip() for k in (rule.condition_keywords_json or []) if k.strip()]
            trigger_seg: Optional[ParsedSegment] = None
            trigger_match_str = ""
            trigger_span = (0, 0)

            for seg in target_segments:
                for ck in cond_keywords:
                    m = re.search(rf"\b{re.escape(ck)}\b", seg.text, re.IGNORECASE)
                    if m and not is_negated_near_match(seg.text, m.start()):
                        trigger_seg = seg
                        trigger_match_str = m.group(0)
                        trigger_span = (m.start(), m.end())
                        break
                if trigger_seg is not None:
                    break

            if trigger_seg is not None:
                satisfied = any(_find_rule_match_in_text(s.text, rule) is not None for s in target_segments)
                if not satisfied:
                    detections.append(
                        RawDetection(
                            source_engine="invariant",
                            category=rule.category,
                            rule_name=f"{rule.code}: {rule.name}",
                            severity=rule.severity,
                            confidence=0.89,
                            segment_index=trigger_seg.segment_index,
                            original_statement=trigger_seg.text,
                            highlighted_text=trigger_match_str or trigger_seg.text,
                            span_start=trigger_span[0],
                            span_end=trigger_span[1] or len(trigger_seg.text),
                            reason=(
                                f"Condition '{trigger_match_str}' triggered invariant '{rule.code}' ({rule.name}), "
                                f"but the mandatory requirement was omitted."
                            ),
                            corrective_action=rule.corrective_action,
                            rule_id=rule.id,
                        )
                    )

    return detections
