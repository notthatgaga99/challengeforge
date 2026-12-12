"""Weighted term rubric over artifact text and challenge criteria.

Each criterion contributes its weight. Coverage is the share of that
criterion's terms found in the artifact. The total is the weighted coverage
on a 0–100 scale, rounded to the nearest integer. No model, no new store.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Sequence

from challengeforge.domain.exceptions import ValidationFailed
from challengeforge.domain.models import EvaluationCriterion

EVALUATOR_NAME = "criteria_rubric_v2"
# v1 breakdowns stay visible. New scores use the explicit-term rule.
_VISIBLE_EVALUATORS = frozenset({EVALUATOR_NAME, "criteria_rubric_v1"})
MAX_MATCH_TERMS = 12
MAX_MATCH_TERM_CHARS = 80

_WORD = re.compile(r"[a-z0-9]{2,}")
_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "the",
        "and",
        "or",
        "of",
        "to",
        "for",
        "in",
        "on",
        "with",
        "by",
        "from",
        "that",
        "this",
        "is",
        "are",
        "be",
        "as",
        "at",
        "it",
        "its",
        "your",
        "you",
    }
)


@dataclass(frozen=True)
class CriterionBreakdown:
    name: str
    weight: int
    matched: tuple[str, ...]
    missing: tuple[str, ...]

    def as_dict(self) -> dict:
        return {
            "name": self.name,
            "weight": self.weight,
            "matched": list(self.matched),
            "missing": list(self.missing),
        }


@dataclass(frozen=True)
class RubricResult:
    score: int
    criteria: tuple[CriterionBreakdown, ...]

    def metadata(self) -> dict:
        return {
            "evaluator": EVALUATOR_NAME,
            "criteria": [item.as_dict() for item in self.criteria],
        }


# Same ceiling as a stored artifact. A dry-run must not accept a larger text.
ARTIFACT_TEXT_MAX_CHARS = 200_000


def artifact_text(data: bytes | None, *, max_chars: int = ARTIFACT_TEXT_MAX_CHARS) -> str:
    """Readable text, or empty when the blob is missing or binary."""
    if not data:
        return ""
    if b"\x00" in data[:1024]:
        return ""
    return data.decode("utf-8", errors="replace")[:max_chars]


def terms_for(name: str, description: str) -> tuple[str, ...]:
    """Fallback answer key when the organizer did not write match terms."""
    raw = f"{name} {description}".lower()
    seen: list[str] = []
    for token in _WORD.findall(raw):
        if token in _STOPWORDS or token in seen:
            continue
        seen.append(token)
    return tuple(seen)


def canonical(token: str) -> str:
    """Fold a regular English plural onto its singular form.

    Whole tokens only. ``retries`` and ``retry`` meet. ``article`` does not
    meet ``art``, and ``retrying`` does not meet ``retry``.
    """
    if len(token) >= 5 and token.endswith("ies"):
        return token[:-3] + "y"
    if len(token) >= 4 and (
        token.endswith("ches") or token.endswith("shes") or (
            token.endswith("es") and token[-3] in "sxz"
        )
    ):
        return token[:-2]
    if len(token) >= 4 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def _canon_tokens(text: str) -> tuple[str, ...]:
    return tuple(canonical(token) for token in _WORD.findall((text or "").lower()))


def term_matches(term: str, haystack: tuple[str, ...]) -> bool:
    """True when the term's words appear in order as whole tokens."""
    needle = _canon_tokens(term)
    if not needle:
        return False
    width = len(needle)
    return any(haystack[index : index + width] == needle for index in range(len(haystack) - width + 1))


def normalize_match_terms(terms: Sequence[str]) -> tuple[str, ...]:
    """Organizer-authored terms. Empty means the caller may fall back."""
    cleaned: list[str] = []
    seen: set[str] = set()
    for raw in terms:
        text = " ".join((raw or "").split())
        if not text:
            continue
        if len(text) > MAX_MATCH_TERM_CHARS:
            raise ValidationFailed(
                f"A match term must be at most {MAX_MATCH_TERM_CHARS} characters."
            )
        if not _WORD.search(text.lower()):
            raise ValidationFailed("A match term needs at least one word.")
        key = text.casefold()
        if key in seen:
            raise ValidationFailed("Match terms must be unique.")
        seen.add(key)
        cleaned.append(text)
    if len(cleaned) > MAX_MATCH_TERMS:
        raise ValidationFailed(
            f"A criterion can have at most {MAX_MATCH_TERMS} match terms."
        )
    return tuple(cleaned)


def scored_terms(criterion: EvaluationCriterion) -> tuple[str, ...]:
    authored = tuple(part.strip() for part in criterion.match_terms if part and part.strip())
    if authored:
        return authored
    return terms_for(criterion.name, criterion.description)


def preview_scored_terms(
    name: str, description: str, match_terms: Sequence[str]
) -> tuple[str, ...]:
    authored = normalize_match_terms(match_terms)
    if authored:
        return authored
    return terms_for(name, description)


def score_sample(sample: str, criteria: Sequence[EvaluationCriterion]) -> RubricResult:
    """Score pasted text with the same rules as an artifact. Nothing is stored."""
    encoded = (sample or "").encode("utf-8")
    return score_rubric(artifact_text(encoded), criteria)


def score_rubric(text: str, criteria: Sequence[EvaluationCriterion]) -> RubricResult:
    """Score 0 when there is nothing to match. Weights must already be >= 1."""
    haystack = _canon_tokens(text or "")
    lines: list[CriterionBreakdown] = []
    scaled = 0
    total_weight = 0
    for criterion in criteria:
        weight = max(1, int(criterion.weight))
        total_weight += weight
        wanted = scored_terms(criterion)
        matched = tuple(term for term in wanted if term_matches(term, haystack))
        missing = tuple(term for term in wanted if not term_matches(term, haystack))
        if wanted:
            # coverage * 1000, then * weight, integer division
            scaled += weight * (len(matched) * 1000 // len(wanted))
        lines.append(
            CriterionBreakdown(
                name=criterion.name,
                weight=weight,
                matched=matched,
                missing=missing,
            )
        )
    if total_weight == 0:
        return RubricResult(score=0, criteria=tuple(lines))
    # scaled/total_weight is coverage in thousandths. Convert to 0–100, nearest.
    score = (scaled + 5 * total_weight) // (10 * total_weight)
    score = min(100, max(0, score))
    return RubricResult(score=score, criteria=tuple(lines))


def public_criteria(metadata: dict | None) -> tuple[CriterionBreakdown, ...]:
    """Participant-facing lines. Other evaluator metadata stays internal."""
    if not metadata or metadata.get("evaluator") not in _VISIBLE_EVALUATORS:
        return ()
    rows = metadata.get("criteria") or []
    parsed: list[CriterionBreakdown] = []
    for row in rows:
        if not isinstance(row, dict) or "name" not in row:
            continue
        parsed.append(
            CriterionBreakdown(
                name=str(row["name"]),
                weight=int(row.get("weight") or 1),
                matched=tuple(str(item) for item in row.get("matched") or []),
                missing=tuple(str(item) for item in row.get("missing") or []),
            )
        )
    return tuple(parsed)
