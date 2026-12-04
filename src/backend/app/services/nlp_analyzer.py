"""Shared NLP Analysis Layer: spaCy NER/POS, TF-IDF Semantic Similarity, Negation & Intent Detection."""

from __future__ import annotations

from collections import Counter
from importlib.util import find_spec
import math
import re
from dataclasses import dataclass
from typing import Any, Optional

from app.config import settings

try:
    import spacy
except Exception:  # pragma: no cover
    spacy = None  # type: ignore[assignment]

try:
    _SENTENCE_TRANSFORMERS_AVAILABLE = find_spec("sentence_transformers") is not None
except (ImportError, ValueError):
    _SENTENCE_TRANSFORMERS_AVAILABLE = False


_NLP_MODEL = None
_SPACY_MODEL_NAME = "unavailable"


def _load_spacy():
    global _NLP_MODEL, _SPACY_MODEL_NAME
    if _NLP_MODEL is not None or spacy is None:
        return _NLP_MODEL
    try:
        # Disable dependency parser for fast ~1-2ms/segment throughput while preserving NER + lemmatizer
        _NLP_MODEL = spacy.load("en_core_web_sm", disable=["parser"])
        _SPACY_MODEL_NAME = "en_core_web_sm"
    except Exception:
        try:
            _NLP_MODEL = spacy.blank("en")
            _SPACY_MODEL_NAME = "spacy_blank_en"
        except Exception:
            _NLP_MODEL = None
            _SPACY_MODEL_NAME = "unavailable"
    return _NLP_MODEL


_NEGATION_PREFIX_RE = re.compile(
    r"\b(?:cannot|can't|can not|won't|will not|never|do not|don't|does not|doesn't|"
    r"unable to|not able to|no guarantee|cannot guarantee|can't guarantee|"
    r"not guaranteed|prohibited from|not allowed to|forbidden to|must not)\b",
    re.IGNORECASE,
)

# Conversational fillers that contain negation words but do NOT negate a subsequent claim.
_NON_DISCLAIMING_NEGATION_RE = re.compile(
    r"\b(?:don't\s+worry|do\s+not\s+worry|never\s+mind|no\s+problem|not\s+a\s+problem)\b",
    re.IGNORECASE,
)

_ADVERSATIVE_SPLIT_RE = re.compile(
    r"\b(?:but|however|though|although|yet)\b",
    re.IGNORECASE,
)

_POSITIVE_LEXICON = {
    "thank", "happy", "glad", "assist", "help", "resolved", "secure", "approved",
    "verified", "welcome", "appreciate", "clear", "transparent", "confirm",
}
_NEGATIVE_LEXICON = {
    "angry", "frustrated", "cancel", "complaint", "fraud", "scam", "error", "denied",
    "unauthorized", "breach", "wrong", "terrible", "delay", "penalty", "default",
}


@dataclass
class SegmentNLPAnalysis:
    sentiment_label: str
    intent_label: str
    entities: list[dict[str, str]]
    lemmas: list[str]
    has_negation: bool


def is_negated_near_match(text: str, match_start: int, window_chars: int = 45) -> bool:
    """Determine if a policy phrase match is negated (e.g. 'we cannot guarantee loan approval')."""
    prefix = text[max(0, match_start - window_chars) : match_start]
    # Check only within the current clause (split on punctuation and adversative conjunctions)
    last_sep = max(prefix.rfind("."), prefix.rfind(";"), prefix.rfind(","), prefix.rfind("!"), prefix.rfind("?"))
    clause_prefix = prefix[last_sep + 1 :] if last_sep != -1 else prefix
    adv_parts = _ADVERSATIVE_SPLIT_RE.split(clause_prefix)
    clause_prefix = adv_parts[-1] if adv_parts else clause_prefix
    # Strip conversational filler negations (e.g. "don't worry your loan is guaranteed")
    cleaned_prefix = _NON_DISCLAIMING_NEGATION_RE.sub(" ", clause_prefix)
    return bool(_NEGATION_PREFIX_RE.search(cleaned_prefix))


def analyze_segment_nlp(text: str) -> SegmentNLPAnalysis:
    """Run tokenization, NER, sentiment, intent, and negation checks on a transcript segment."""
    nlp = _load_spacy()
    entities: list[dict[str, str]] = []
    lemmas: list[str] = []

    if nlp is not None:
        doc = nlp(text)
        lemmas = [t.lemma_.lower() for t in doc if not t.is_punct and not t.is_space]
        for ent in doc.ents:
            entities.append({"text": ent.text, "label": ent.label_})
    else:
        lemmas = re.findall(r"[a-z0-9']+", text.lower())

    # Deterministic financial/numeric entity augmentation
    for m in re.finditer(r"\$\s?\d[\d,]*(?:\.\d{1,2})?", text):
        entities.append({"text": m.group(0), "label": "MONEY"})
    for m in re.finditer(r"\b\d+(?:\.\d+)?\s?%", text):
        entities.append({"text": m.group(0), "label": "PERCENT"})

    lowered = text.lower()
    pos_hits = sum(1 for w in _POSITIVE_LEXICON if w in lowered)
    neg_hits = sum(1 for w in _NEGATIVE_LEXICON if w in lowered)
    if neg_hits > pos_hits:
        sentiment = "negative"
    elif pos_hits > neg_hits:
        sentiment = "positive"
    else:
        sentiment = "neutral"

    intent = classify_intent(lowered)
    has_neg = bool(_NEGATION_PREFIX_RE.search(lowered))

    return SegmentNLPAnalysis(
        sentiment_label=sentiment,
        intent_label=intent,
        entities=entities[:15],
        lemmas=lemmas,
        has_negation=has_neg,
    )


def classify_intent(lowered_text: str) -> str:
    if any(k in lowered_text for k in ("loan", "mortgage", "apr", "interest rate", "credit line", "approval")):
        return "lending_offer"
    if any(k in lowered_text for k in ("invest", "return", "stock", "crypto", "portfolio", "yield")):
        return "investment_advice"
    if any(k in lowered_text for k in ("disclosure", "terms and conditions", "subject to", "variable rate", "fdic")):
        return "compliance_disclosure"
    if any(k in lowered_text for k in ("ssn", "social security", "password", "pin", "cvv", "card number", "account number")):
        return "identity_or_credential"
    if any(k in lowered_text for k in ("fee", "charge", "refund", "billing", "invoice", "waive")):
        return "billing_support"
    if any(k in lowered_text for k in ("complaint", "manager", "escalate", "unacceptable", "cancel")):
        return "escalation_or_complaint"
    return "general_inquiry"


_STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "be", "been", "to", "of",
    "and", "or", "in", "on", "at", "for", "with", "this", "that", "it", "you",
    "your", "we", "our", "i", "my", "by", "as",
}


def _vectorize(text: str) -> tuple[Counter[str], Counter[str]]:
    words = [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in _STOPWORDS]
    w_grams: list[str] = list(words)
    w_grams.extend(f"{words[i]}_{words[i + 1]}" for i in range(len(words) - 1))

    cleaned = " ".join(words)
    c_grams: list[str] = []
    if len(cleaned) >= 3:
        padded = f" {cleaned} "
        for n in (3, 4):
            c_grams.extend(padded[i : i + n] for i in range(len(padded) - n + 1))

    return Counter(w_grams), Counter(c_grams)


def _cosine(a: Counter[str], b: Counter[str]) -> float:
    if not a or not b:
        return 0.0
    if len(a) > len(b):
        a, b = b, a
    dot = sum(val * b[k] for k, val in a.items() if k in b)
    if dot == 0:
        return 0.0
    norm_a = math.sqrt(sum(v * v for v in a.values()))
    norm_b = math.sqrt(sum(v * v for v in b.values()))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


class SemanticMatcher:
    """High-throughput hybrid word + char-ngram cosine similarity scorer with reference caching."""

    def __init__(self) -> None:
        self._ref_cache: dict[str, tuple[Counter[str], Counter[str]]] = {}

    def _get_ref_vec(self, phrase: str) -> tuple[Counter[str], Counter[str]]:
        vec = self._ref_cache.get(phrase)
        if vec is None:
            vec = _vectorize(phrase)
            self._ref_cache[phrase] = vec
        return vec

    def best_match(self, utterance: str, reference_phrases: list[str]) -> tuple[float, Optional[str]]:
        if not utterance.strip() or not reference_phrases:
            return 0.0, None

        u_word, u_char = _vectorize(utterance)
        best_score = 0.0
        best_phrase: Optional[str] = None
        for phrase in reference_phrases:
            r_word, r_char = self._get_ref_vec(phrase)
            score = 0.65 * _cosine(u_word, r_word) + 0.35 * _cosine(u_char, r_char)
            if score > best_score:
                best_score = score
                best_phrase = phrase

        return round(best_score, 4), best_phrase


semantic_matcher = SemanticMatcher()


def get_nlp_capabilities() -> dict[str, Any]:
    _load_spacy()
    return {
        "spacy_installed": spacy is not None,
        "spacy_model": _SPACY_MODEL_NAME,
        "sentence_transformers_installed": _SENTENCE_TRANSFORMERS_AVAILABLE,
        "tfidf_semantic_similarity_active": True,
        "llm_integration_configured": bool(settings.openai_api_key),
        "llm_model": settings.openai_model if settings.openai_api_key else None,
    }
