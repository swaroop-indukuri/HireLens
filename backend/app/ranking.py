"""Turn stored ratings into the current score. Pure code, no AI: weights are applied here, so
changing a weight re-ranks everybody instantly without another AI call."""

from dataclasses import dataclass

from app.models import Candidate, Criterion, Job, Score
from app.screening.schema import Criterion as AICriterion
from app.screening.scoring import Evidence, ScoreResult, StoredRating, score_candidate

REVEALED_STAGES = {"shortlisted", "interview", "offer", "hired"}
STAGES = ["new", "shortlisted", "interview", "offer", "hired", "rejected"]
BANDS = ["Strong", "Possible", "Not yet matched", "Review"]


@dataclass
class Effective:
    result: ScoreResult | None
    stale: bool  # criteria were added after this resume was screened: re-upload to rate them
    ratings: dict[str, StoredRating]


def to_ai_criteria(rows: list[Criterion]) -> list[AICriterion]:
    return [
        AICriterion(
            id=str(c.id), name=c.name, type=c.type, must_have=c.must_have, weight=c.weight,
            description=c.description,
        )
        for c in rows
    ]  # fmt: skip


def stored_ratings(raw: dict) -> dict[str, StoredRating]:
    out = {}
    for cid, r in (raw or {}).items():
        out[cid] = StoredRating(
            criterion_id=cid,
            rating=int(r.get("rating", 0)),
            must_have_status=r.get("must_have_status"),
            evidence=tuple(
                Evidence(e["quote"], bool(e["verified"])) for e in r.get("evidence", [])
            ),
        )
    return out


def effective_score(criteria: list[Criterion], score: Score | None) -> Effective:
    ratings = stored_ratings(score.ratings if score else {})
    if score is None or not criteria:
        return Effective(None, False, ratings)
    stale = False
    full = dict(ratings)
    for c in criteria:
        if str(c.id) not in full:  # added after screening: unknown, not zero-by-merit
            stale = True
            full[str(c.id)] = StoredRating(str(c.id), 0, "unclear" if c.must_have else None, ())
    return Effective(score_candidate(to_ai_criteria(criteria), full), stale, full)


def revealed(job: Job, cand: Candidate) -> bool:
    return (not job.blind_mode) or cand.stage in REVEALED_STAGES


def display_name(job: Job, cand: Candidate) -> str:
    if revealed(job, cand):
        name = (cand.contact or {}).get("name")
        if name:
            return name
    return f"Candidate {str(cand.id)[:6]}"


def band_of(cand: Candidate, eff: Effective) -> str | None:
    return cand.override_band or (eff.result.band if eff.result else None)
