"""Score calculation. Pure functions: no AI, no database.

total = sum(weight * rating / 4) / sum(weight) * 100

Rules (from the product brief):
- The AI never supplies the total; code computes it from stored ratings.
- A rating with no verified evidence quote is not trusted: it counts as 0 and is flagged.
- A must-have the AI marked "met" without a verified quote is treated as "unclear".
- Any unclear must-have puts the candidate in "Review". Nobody is ever auto-rejected: a
  must-have that is "not_met" is only surfaced as a flag.
"""

from dataclasses import dataclass, field
from typing import Literal

from app.screening.schema import Criterion, MustHaveStatus

Band = Literal["Strong", "Possible", "Not yet matched", "Review"]


@dataclass(frozen=True)
class Evidence:
    quote: str
    verified: bool


@dataclass(frozen=True)
class StoredRating:
    criterion_id: str
    rating: int
    must_have_status: MustHaveStatus | None = None
    evidence: tuple[Evidence, ...] = ()

    @property
    def has_verified_evidence(self) -> bool:
        return any(e.verified for e in self.evidence)


@dataclass(frozen=True)
class Thresholds:
    strong: float = 70.0
    possible: float = 40.0


@dataclass
class CriterionScore:
    criterion_id: str
    weight: int
    raw_rating: int
    effective_rating: int
    points: float  # contribution to the 0-100 total
    must_have: bool
    must_have_status: MustHaveStatus | None  # effective status
    flags: list[str] = field(default_factory=list)


@dataclass
class ScoreResult:
    total: float
    band: Band
    criteria: list[CriterionScore]
    unclear_must_haves: list[str]
    unmet_must_haves: list[str]  # flag only, never a rejection


class MissingRating(ValueError):
    """Stored ratings do not cover every criterion (e.g. a criterion was added later)."""


def score_candidate(
    criteria: list[Criterion],
    ratings: dict[str, StoredRating],
    thresholds: Thresholds = Thresholds(),
) -> ScoreResult:
    if not criteria:
        raise ValueError("cannot score without criteria")
    missing = [c.id for c in criteria if c.id not in ratings]
    if missing:
        raise MissingRating(f"no stored rating for criteria {missing}")

    weight_sum = sum(c.weight for c in criteria)
    results: list[CriterionScore] = []
    unclear: list[str] = []
    unmet: list[str] = []

    for c in criteria:
        r = ratings[c.id]
        flags: list[str] = []
        verified = r.has_verified_evidence

        effective = r.rating
        if r.rating > 0 and not verified:
            effective = 0
            flags.append("unverified_evidence")

        status: MustHaveStatus | None = None
        if c.must_have:
            status = r.must_have_status or "unclear"
            if status == "met" and not verified:
                status = "unclear"
                if "unverified_evidence" not in flags:
                    flags.append("unverified_evidence")
            if status == "unclear":
                unclear.append(c.id)
            elif status == "not_met":
                unmet.append(c.id)

        results.append(
            CriterionScore(
                criterion_id=c.id,
                weight=c.weight,
                raw_rating=r.rating,
                effective_rating=effective,
                points=c.weight * effective / 4 / weight_sum * 100,
                must_have=c.must_have,
                must_have_status=status,
                flags=flags,
            )
        )

    total = round(sum(x.points for x in results), 1)
    band: Band
    if unclear:
        band = "Review"
    elif total >= thresholds.strong:
        band = "Strong"
    elif total >= thresholds.possible:
        band = "Possible"
    else:
        band = "Not yet matched"
    return ScoreResult(total, band, results, unclear, unmet)
