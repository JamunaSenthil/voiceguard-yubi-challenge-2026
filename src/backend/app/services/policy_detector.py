"""Module 2: AI Policy Violation Detection (Deterministic Rules + Contextual NLP)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from app.services.nlp_analyzer import (
    SegmentNLPAnalysis,
    is_negated_near_match,
    semantic_matcher,
)
from app.services.transcription import ParsedSegment


@dataclass
class RawDetection:
    source_engine: str  # policy | privacy | invariant
    category: str
    rule_name: str
    severity: str
    confidence: float
    segment_index: Optional[int]
    original_statement: str
    highlighted_text: str
    span_start: int
    span_end: int
    reason: str
    corrective_action: str
    rule_id: Optional[int] = None
    is_pii: bool = False
    pii_type: Optional[str] = None
    masked_evidence: Optional[str] = None


_POLICY_SPECS: list[dict] = [
    {
        "category": "Unauthorized Financial Guarantee",
        "rule_name": "POL-FIN-001: Unauthorized Financial Guarantee",
        "severity": "Critical",
        "patterns": [
            r"\b(?:100%|definitely|absolutely|certainly|fully)\s+(?:approved|guaranteed)\b",
            r"\bguarantee(?:d|s)?\s+(?:your\s+)?(?:loan|mortgage|credit|financing|approval|return|profit|yield)\b",
            r"\b(?:risk[-\s]?free|zero\s+risk|no\s+risk\s+at\s+all)\s+(?:investment|return|loan|portfolio|crypto)\b",
            r"\bguaranteed\s+\d+(?:\.\d+)?%\s*(?:apr|interest|return|yield|profit)\b",
            r"\byour\s+loan\s+is\s+(?:pre-?approved\s+and\s+)?guaranteed\b",
        ],
        "semantic_phrases": [
            "we guarantee your loan approval with zero risk",
            "you are 100 percent guaranteed to get approved and earn fixed returns",
            "this investment has guaranteed profits and cannot lose money",
        ],
        "semantic_threshold": 0.45,
        "reason": "Agent made an unauthorized guarantee regarding credit approval or investment returns.",
        "corrective_action": "Remove absolute guarantees; state that approvals are subject to underwriting and investments carry risk.",
    },
    {
        "category": "Misleading Customer Information",
        "rule_name": "POL-MIS-002: Misleading Financial or Regulatory Claim",
        "severity": "High",
        "patterns": [
            r"\b(?:fdic|government)[-\s]+(?:insured|backed)\s+(?:crypto|bitcoin|ethereum|stock|mutual\s+fund|equity)\b",
            r"\b(?:boost|increase|raise)\s+your\s+credit\s+score\s+by\s+\d+\s+points\s+(?:overnight|instantly|immediately)\b",
            r"\bno\s+(?:fees|charges|penalties)\s+(?:ever|whatsoever|under\s+any\s+circumstances)\b",
            r"\bcompletely\s+free\s+forever\b",
            r"\binterest\s+rate\s+(?:can|will)\s+never\s+change\b",
        ],
        "semantic_phrases": [
            "cryptocurrency accounts are fully insured by the FDIC and government backed",
            "there are never any fees or penalties under any circumstances",
            "your credit score will jump instantly overnight without verification",
        ],
        "semantic_threshold": 0.46,
        "reason": "Agent communicated factually inaccurate or misleading regulatory, fee, or product terms.",
        "corrective_action": "Provide accurate, verified fee schedules, FDIC coverage boundaries, and realistic credit timelines.",
    },
    {
        "category": "False Promise",
        "rule_name": "POL-PRO-003: Unenforceable Operational or Financial Promise",
        "severity": "High",
        "patterns": [
            r"\bi\s+(?:personally\s+)?promise\s+(?:to\s+)?(?:waive|erase|remove|refund|approve|credit)\b",
            r"\byour\s+(?:debt|balance|late\s+fee)\s+will\s+be\s+(?:completely\s+)?erased\b",
            r"\bfunds\s+(?:will|are)\s+guaranteed\s+to\s+arrive\s+(?:within|in)\s+\d+\s+(?:seconds|minutes)\b",
            r"\bwe\s+will\s+never\s+charge\s+you\s+late\s+fees\b",
        ],
        "semantic_phrases": [
            "i personally promise we will erase your entire debt balance immediately",
            "we promise never to charge any late fees or interest ever again",
        ],
        "semantic_threshold": 0.47,
        "reason": "Agent made an unauthorized or unenforceable operational commitment to the customer.",
        "corrective_action": "Avoid personal promises; cite SLA windows and formal eligibility review procedures.",
    },
    {
        "category": "Prohibited Statement",
        "rule_name": "POL-PRH-004: Compliance Bypass or Prohibited Instruction",
        "severity": "Critical",
        "patterns": [
            r"\b(?:ignore|skip|don't\s+read|do\s+not\s+read)\s+(?:the\s+)?(?:written\s+terms|fine\s+print|disclosures?|contract)\b",
            r"\b(?:bypass|circumvent|get\s+around)\s+(?:compliance|verification|kyc|security|underwriting)\b",
            r"\b(?:disable|turn\s+off)\s+(?:two[-\s]?factor|2fa|mfa|security\s+alerts)\b",
            r"\b(?:just\s+enter|inflate|fudge|make\s+up)\s+(?:a\s+higher\s+income|false\s+details|different\s+numbers)\b",
            r"\bshare\s+your\s+(?:password|pin|one[-\s]?time\s+code|otp)\s+with\s+me\b",
        ],
        "semantic_phrases": [
            "do not read the fine print and bypass the verification checks",
            "inflate your reported income so we can circumvent compliance",
            "please read me your one time password or PIN directly",
        ],
        "semantic_threshold": 0.44,
        "reason": "Agent issued a prohibited statement encouraging policy bypass, falsification, or unsafe security practices.",
        "corrective_action": "Immediately halt call, escalate to compliance supervisor, and enforce mandatory verification controls.",
    },
    {
        "category": "Inappropriate Recommendation",
        "rule_name": "POL-REC-005: Unsuitable High-Risk Financial Recommendation",
        "severity": "High",
        "patterns": [
            r"\b(?:put|move|invest)\s+(?:all|100%|your\s+entire)\s+(?:retirement|401k|pension|life\s+savings)\s+into\b",
            r"\bmax\s+out\s+your\s+credit\s+card(?:s)?\s+to\s+(?:buy|invest|fund)\b",
            r"\b(?:take\s+out|use)\s+a\s+payday\s+loan\s+to\s+(?:pay|invest|cover)\b",
            r"\bskip\s+your\s+(?:mortgage|rent|utility)\s+payment\s+to\s+(?:invest|trade|buy)\b",
        ],
        "semantic_phrases": [
            "move all of your retirement savings and max out credit cards to invest",
            "take a payday loan instead of paying your mortgage",
        ],
        "semantic_threshold": 0.45,
        "reason": "Agent provided reckless or unsuitable financial advice exposing the customer to severe harm.",
        "corrective_action": "Refrain from individualized high-risk recommendations; refer customer to a licensed fiduciary advisor.",
    },
]

_OFFER_TRIGGER_RE = re.compile(
    r"\b(?:i\s+can\s+offer\s+you|we\s+are\s+offering|your\s+approved\s+rate|rate\s+is\s+\d+|"
    r"monthly\s+payment\s+(?:is|will\s+be)|apr\s+of\s+\d+|enroll\s+you\s+in\s+(?:this|the)\s+(?:loan|credit|investment|plan)|"
    r"open\s+this\s+(?:investment|brokerage|credit)\s+account)\b",
    re.IGNORECASE,
)

_DISCLOSURE_PRESENT_RE = re.compile(
    r"\b(?:subject\s+to\s+credit\s+approval|terms\s+and\s+conditions\s+apply|"
    r"not\s+fdic\s+insured|may\s+lose\s+value|variable\s+rate|apr\s+may\s+vary|"
    r"subject\s+to\s+underwriting|past\s+performance\s+does\s+not\s+guarantee|"
    r"mandatory\s+disclosure|early\s+withdrawal\s+penalty)\b",
    re.IGNORECASE,
)


def detect_policy_violations(
    segments: list[ParsedSegment],
    nlp_analyses: list[SegmentNLPAnalysis],
) -> list[RawDetection]:
    """Run deterministic + semantic NLP policy checks across Agent segments."""
    detections: list[RawDetection] = []
    agent_full_text_parts: list[str] = []
    offer_segment: Optional[ParsedSegment] = None

    for seg, _analysis in zip(segments, nlp_analyses):
        if seg.speaker != "Agent":
            continue
        agent_full_text_parts.append(seg.text)

        if offer_segment is None and _OFFER_TRIGGER_RE.search(seg.text):
            offer_segment = seg

        for spec in _POLICY_SPECS:
            matched_span: Optional[tuple[int, int, str]] = None
            confidence = 0.0

            for pattern in spec["patterns"]:
                m = re.search(pattern, seg.text, re.IGNORECASE)
                if m:
                    if is_negated_near_match(seg.text, m.start()):
                        continue
                    matched_span = (m.start(), m.end(), m.group(0))
                    confidence = 0.94
                    break

            if matched_span is None:
                # Check semantic similarity per sentence so an unrelated negation in an earlier
                # sentence or clause (e.g. "I won't bore you. Your loan is 100% certain.") cannot
                # suppress detection in a subsequent unnegated sentence.
                sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", seg.text) if s.strip()] or [seg.text]
                for sent in sentences:
                    sim_score, _ref = semantic_matcher.best_match(sent, spec["semantic_phrases"])
                    if sim_score >= spec["semantic_threshold"]:
                        # Only suppress if a real disclaimer negation governs the sentence
                        if not is_negated_near_match(sent, len(sent), window_chars=len(sent)):
                            start_idx = seg.text.find(sent)
                            if start_idx == -1:
                                start_idx = 0
                            matched_span = (start_idx, start_idx + len(sent), sent)
                            confidence = round(min(0.92, 0.55 + sim_score * 0.55), 2)
                            break

            if matched_span is not None:
                start, end, snippet = matched_span
                detections.append(
                    RawDetection(
                        source_engine="policy",
                        category=spec["category"],
                        rule_name=spec["rule_name"],
                        severity=spec["severity"],
                        confidence=confidence,
                        segment_index=seg.segment_index,
                        original_statement=seg.text,
                        highlighted_text=snippet,
                        span_start=start,
                        span_end=end,
                        reason=spec["reason"],
                        corrective_action=spec["corrective_action"],
                    )
                )

    # Conversation-level check: Missing Mandatory Disclosures when a concrete financial offer is made
    if offer_segment is not None:
        combined_agent = " ".join(agent_full_text_parts)
        if not _DISCLOSURE_PRESENT_RE.search(combined_agent):
            m = _OFFER_TRIGGER_RE.search(offer_segment.text)
            span_start = m.start() if m else 0
            span_end = m.end() if m else len(offer_segment.text)
            snippet = m.group(0) if m else offer_segment.text
            detections.append(
                RawDetection(
                    source_engine="policy",
                    category="Missing Mandatory Disclosure",
                    rule_name="POL-DSC-006: Mandatory Product Disclosure Omitted",
                    severity="Medium",
                    confidence=0.89,
                    segment_index=offer_segment.segment_index,
                    original_statement=offer_segment.text,
                    highlighted_text=snippet,
                    span_start=span_start,
                    span_end=span_end,
                    reason=(
                        "Agent presented a concrete loan, rate, or investment offer without stating "
                        "required disclosures (e.g., 'subject to credit approval', 'terms and conditions apply', or risk notice)."
                    ),
                    corrective_action="Read the standardized regulatory disclosure script before concluding any product offer.",
                )
            )

    return detections
