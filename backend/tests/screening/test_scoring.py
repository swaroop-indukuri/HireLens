import pytest

from app.screening.schema import Criterion
from app.screening.scoring import (
    Evidence,
    MissingRating,
    StoredRating,
    Thresholds,
    score_candidate,
)


def sr(cid, rating, status=None, verified=True):
    ev = (Evidence("quote", verified),) if rating > 0 or status == "met" else ()
    return StoredRating(cid, rating, status, ev)


def ratings(criteria, values, statuses=None):
    statuses = statuses or {}
    return {c.id: sr(c.id, v, statuses.get(c.id)) for c, v in zip(criteria, values, strict=True)}


def test_all_top_ratings_give_100(criteria):
    res = score_candidate(criteria, ratings(criteria, [4, 4, 4], {"c2": "met", "c3": "met"}))
    assert res.total == 100.0
    assert res.band == "Strong"


def test_all_zero_gives_0(criteria):
    stored = ratings(criteria, [0, 0, 0], {"c2": "not_met", "c3": "not_met"})
    res = score_candidate(criteria, stored)
    assert res.total == 0.0
    assert res.band == "Not yet matched"


def test_weighted_maths(criteria):
    # weights 5,3,2 ; ratings 4,2,0 -> (5*1 + 3*0.5 + 0) / 10 * 100 = 65
    res = score_candidate(criteria, ratings(criteria, [4, 2, 0], {"c2": "met", "c3": "not_met"}))
    assert res.total == pytest.approx(65.0)
    assert [round(c.points, 1) for c in res.criteria] == [50.0, 15.0, 0.0]


def test_changing_weights_recalculates_from_stored_ratings(criteria):
    stored = ratings(criteria, [4, 2, 0], {"c2": "met", "c3": "not_met"})
    assert score_candidate(criteria, stored).total == pytest.approx(65.0)
    reweighted = [
        c.model_copy(update={"weight": 1 if c.id == "c1" else c.weight}) for c in criteria
    ]
    # weights 1,3,2 -> (1*1 + 3*0.5) / 6 * 100 = 41.666...
    assert score_candidate(reweighted, stored).total == pytest.approx(41.7)


def test_scaling_all_weights_together_does_not_change_the_score(criteria):
    stored = ratings(criteria, [3, 2, 1], {"c2": "met", "c3": "met"})
    scaled = [c.model_copy(update={"weight": c.weight * 2}) for c in criteria]  # 10, 6, 4
    assert score_candidate(scaled, stored).total == score_candidate(criteria, stored).total


def test_band_boundaries_are_inclusive():
    crit = [Criterion(id="a", name="a", weight=10)]
    t = Thresholds(strong=75.0, possible=50.0)
    assert score_candidate(crit, {"a": sr("a", 3)}, t).band == "Strong"  # 75.0
    assert score_candidate(crit, {"a": sr("a", 2)}, t).band == "Possible"  # 50.0
    assert score_candidate(crit, {"a": sr("a", 1)}, t).band == "Not yet matched"  # 25.0


def test_default_thresholds_70_and_40():
    crit = [Criterion(id=str(i), name="n", weight=1) for i in range(10)]

    # 10 criteria, 28/40 -> 70.0 exactly ; 16/40 -> 40.0 exactly ; 15/40 -> 37.5
    def band(total_rating_points):
        vals = [4] * (total_rating_points // 4) + [total_rating_points % 4]
        vals += [0] * (10 - len(vals))
        stored = {c.id: sr(c.id, v) for c, v in zip(crit, vals, strict=True)}
        return score_candidate(crit, stored)

    assert band(28).total == 70.0 and band(28).band == "Strong"
    assert band(27).band == "Possible"
    assert band(16).total == 40.0 and band(16).band == "Possible"
    assert band(15).band == "Not yet matched"


def test_unclear_must_have_goes_to_review_even_with_perfect_score(criteria):
    stored = ratings(criteria, [4, 4, 4], {"c2": "met", "c3": "unclear"})
    res = score_candidate(criteria, stored)
    assert res.band == "Review"
    assert res.unclear_must_haves == ["c3"]


def test_missing_status_on_must_have_counts_as_unclear(criteria):
    stored = ratings(criteria, [4, 4, 4], {"c3": "met"})  # c2 has no status
    assert score_candidate(criteria, stored).band == "Review"


def test_not_met_must_have_is_flag_only_never_rejection(criteria):
    stored = ratings(criteria, [4, 4, 0], {"c2": "met", "c3": "not_met"})
    res = score_candidate(criteria, stored)
    assert res.unmet_must_haves == ["c3"]
    assert res.band != "Review"
    assert res.total == pytest.approx(80.0)  # (5+3)/10: still scored, still shown


def test_rating_without_verified_evidence_is_not_trusted(criteria):
    stored = {
        "c1": sr("c1", 4, verified=False),
        "c2": sr("c2", 4, "met"),
        "c3": sr("c3", 4, "met"),
    }
    res = score_candidate(criteria, stored)
    c1 = res.criteria[0]
    assert (c1.raw_rating, c1.effective_rating) == (4, 0)
    assert "unverified_evidence" in c1.flags
    assert res.total == pytest.approx(50.0)  # only c2, c3 count: (3+2)/10*100


def test_met_must_have_with_only_fake_quote_becomes_unclear(criteria):
    stored = {
        "c1": sr("c1", 4),
        "c2": sr("c2", 4, "met", verified=False),
        "c3": sr("c3", 4, "met"),
    }
    res = score_candidate(criteria, stored)
    assert res.band == "Review"
    assert res.unclear_must_haves == ["c2"]
    assert res.criteria[1].must_have_status == "unclear"


def test_rating_with_no_quotes_at_all_is_unverified(criteria):
    stored = {c.id: StoredRating(c.id, 3, "met" if c.must_have else None) for c in criteria}
    res = score_candidate(criteria, stored)
    assert res.total == 0.0
    assert res.band == "Review"


def test_missing_stored_rating_raises(criteria):
    with pytest.raises(MissingRating):
        score_candidate(criteria, {"c1": sr("c1", 4)})


def test_no_criteria_raises():
    with pytest.raises(ValueError):
        score_candidate([], {})
