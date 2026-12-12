"""Weighted term rubric over artifact text and challenge criteria.

Each criterion contributes its weight. Coverage is the share of that
criterion's terms found in the artifact. The total is the weighted coverage
on a 0–100 scale, rounded to the nearest integer. No model, no new store.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Sequence

from challengeforge.domain.models import EvaluationCriterion

EVALUATOR_NAME = "criteria_rubric_v1"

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


def artifact_text(data: bytes | None, *, max_chars: int = 200_000) -> str:
    """Readable text, or empty when the blob is missing or binary."""
    if not data:
        return ""
    if b"\x00" in data[:1024]:
        return ""
    return data.decode("utf-8", errors="replace")[:max_chars]


def terms_for(name: str, description: str) -> tuple[str, ...]:
    raw = f"{name} {description}".lower()
    seen: list[str] = []
    for token in _WORD.findall(raw):
        if token in _STOPWORDS or token in seen:
            continue
        seen.append(token)
    return tuple(seen)


def score_rubric(text: str, criteria: Sequence[EvaluationCriterion]) -> RubricResult:
    """Score 0 when there is nothing to match. Weights must already be >= 1."""
    haystack = set(_WORD.findall((text or "").lower()))
    lines: list[CriterionBreakdown] = []
    scaled = 0
    total_weight = 0
    for criterion in criteria:
        weight = max(1, int(criterion.weight))
        total_weight += weight
        wanted = terms_for(criterion.name, criterion.description)
        matched = tuple(term for term in wanted if term in haystack)
        missing = tuple(term for term in wanted if term not in haystack)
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
    if not metadata or metadata.get("evaluator") != EVALUATOR_NAME:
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
