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
