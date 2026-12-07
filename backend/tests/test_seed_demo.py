import uuid

from sqlalchemy import select

from app.models import Criterion, Job, Organisation, User
from app.seed_demo import seed

from .conftest import auth, make_token


def test_seed_creates_read_only_demo_and_is_idempotent(db, client, private_key):
    demo_user = uuid.uuid4()
    seed(db, demo_user, "demo@example.com")
    seed(db, demo_user, "demo@example.com")

    orgs = db.scalars(select(Organisation)).all()
    assert len(orgs) == 1 and orgs[0].is_demo
    assert len(db.scalars(select(User)).all()) == 1
    assert len(db.scalars(select(Job)).all()) == 1
    assert len(db.scalars(select(Criterion)).all()) == 5

    h = auth(make_token(private_key, demo_user))
    assert len(client.get("/jobs", headers=h).json()) == 1
    assert client.post("/jobs", json={"title": "Nope nope"}, headers=h).status_code == 403


# ---------- evaluation data in the demo organisation ----------


def _mock_outcomes(n=6):
    from app.screening.provider import MockProvider
    from evaluation import runner

    files = [(f"resumes/software_{i:02d}.{e}", "software")
             for i, e in [(1, "pdf"), (2, "docx"), (3, "txt")]]  # fmt: skip
    files += [("resumes/mechanical_T4_scanned.pdf", "mechanical"),
              ("resumes/driver_01.pdf", "driver")]  # fmt: skip
    out: dict = {}
    runner.screen_many(__import__("evaluation.dataset", fromlist=["DATA"]).DATA, files,
                       MockProvider(), out)  # fmt: skip
    return out


META = {"provider_kind": "gemini", "model": "test-model", "date": "2026-01-01"}


def test_seed_evaluation_loads_scored_and_scanned_candidates_into_the_demo_org(db):
    import pytest

    from app.models import Candidate, Criterion, Job, ProcessingQueue, Resume, Score
    from app.seed_demo import seed_evaluation

    org = seed(db, uuid.uuid4())
    out = _mock_outcomes()
    counts = seed_evaluation(db, org, out, META)
    assert counts == {"candidates": 5, "scored": 4, "needs_attention": 1}

    # the base sample job was replaced by one job per role
    jobs = db.scalars(select(Job)).all()
    assert len(jobs) == 4 and all(j.org_id == org.id for j in jobs)
    assert all("fictional" in j.title.lower() for j in jobs)
    assert len(db.scalars(select(Criterion)).all()) == 24

    # every row belongs to the demo org, and scores are keyed by real criterion ids
    crit_ids = {str(c.id) for c in db.scalars(select(Criterion)).all()}
    for model in (Candidate, Resume, Score, ProcessingQueue):
        assert all(r.org_id == org.id for r in db.scalars(select(model)).all())
    for sc in db.scalars(select(Score)).all():
        assert set(sc.ratings) <= crit_ids and sc.total is not None and sc.band
    q = db.scalars(select(ProcessingQueue)).all()
    assert len(q) == 1 and q[0].status == "needs_attention"
    assert db.scalars(select(Resume)).first().text_redacted

    # candidate contact data is fictional
    for c in db.scalars(select(Candidate)).all():
        assert c.contact["email"].endswith("@example.com")

    # running again replaces instead of duplicating
    seed_evaluation(db, org, out, META)
    assert len(db.scalars(select(Candidate)).all()) == 5
    assert len(db.scalars(select(Job)).all()) == 4

    with pytest.raises(ValueError, match="mock"):
        seed_evaluation(db, org, out, {**META, "provider_kind": "mock"})
    seed_evaluation(db, org, out, {**META, "provider_kind": "mock"}, allow_mock=True)


def test_seed_evaluation_refuses_a_real_organisation(db):
    import pytest

    from app.models import Organisation
    from app.seed_demo import seed_evaluation

    real = Organisation(name="Real Co", is_demo=False)
    db.add(real)
    db.commit()
    with pytest.raises(ValueError, match="non-demo"):
        seed_evaluation(db, real, {}, META)


def test_demo_user_sees_seeded_candidates_but_cannot_change_them(db, client, private_key):
    from app.seed_demo import seed_evaluation

    demo_user = uuid.uuid4()
    org = seed(db, demo_user)
    seed_evaluation(db, org, _mock_outcomes(), META)
    h = auth(make_token(private_key, demo_user))
    titles = [j["title"] for j in client.get("/jobs", headers=h).json()]
    assert len(titles) == 4
    assert client.delete("/jobs/" + client.get("/jobs", headers=h).json()[0]["id"], headers=h
                         ).status_code == 403  # fmt: skip
