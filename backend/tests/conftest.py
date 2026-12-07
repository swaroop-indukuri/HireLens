import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import Settings, get_settings
from app.db import get_db
from app.main import app
from app.models import (
    AuditLog,
    Base,
    Candidate,
    Criterion,
    Job,
    Note,
    Organisation,
    ProcessingQueue,
    Resume,
    Score,
    StageHistory,
    User,
)
from app.security import TokenVerifier, get_verifier

SUPABASE_URL = "https://test.supabase.co"
ISSUER = f"{SUPABASE_URL}/auth/v1"


@pytest.fixture(scope="session")
def private_key():
    return ec.generate_private_key(ec.SECP256R1())


@pytest.fixture
def settings() -> Settings:
    return Settings(supabase_url=SUPABASE_URL, database_url="sqlite://")


@pytest.fixture
def engine():
    eng = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )

    @event.listens_for(eng, "connect")
    def _fk_on(dbapi_conn, _):
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(eng)
    return eng


@pytest.fixture
def db(engine) -> Session:
    with sessionmaker(bind=engine, expire_on_commit=False)() as s:
        yield s


@pytest.fixture
def make_client(engine, private_key, settings):
    def build(**setting_overrides) -> TestClient:
        s = settings.model_copy(update=setting_overrides)
        factory = sessionmaker(bind=engine, expire_on_commit=False)

        def _db():
            with factory() as session:
                yield session

        app.dependency_overrides[get_db] = _db
        app.dependency_overrides[get_settings] = lambda: s
        app.dependency_overrides[get_verifier] = lambda: TokenVerifier(
            s, lambda _token: private_key.public_key()
        )
        return TestClient(app)

    yield build
    app.dependency_overrides.clear()


@pytest.fixture
def client(make_client) -> TestClient:
    return make_client()


def make_token(private_key, sub: uuid.UUID | str, email: str | None = "u@example.com", **over):
    claims = {
        "sub": str(sub),
        "email": email,
        "aud": "authenticated",
        "iss": ISSUER,
        "exp": datetime.now(UTC) + timedelta(hours=1),
        **over,
    }
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, private_key, algorithm="ES256", headers={"kid": "test"})


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


class World:
    """Two organisations, each with a full set of rows in every tenant table."""

    def __init__(self):
        self.orgs: dict[str, dict] = {}


def _populate_org(db: Session, name: str, *, is_demo=False) -> dict:
    org = Organisation(name=name, is_demo=is_demo)
    db.add(org)
    db.flush()
    users = {}
    for role in ("admin", "recruiter", "viewer"):
        u = User(org_id=org.id, auth_user_id=uuid.uuid4(), email=f"{role}@{name}.test", role=role)
        db.add(u)
        users[role] = u
    db.flush()
    job = Job(org_id=org.id, title=f"{name} job", description="d", created_by=users["admin"].id)
    db.add(job)
    db.flush()
    crit = Criterion(org_id=org.id, job_id=job.id, name="Welding", weight=5)
    cand = Candidate(org_id=org.id, job_id=job.id, contact={"email": f"c@{name}.test"})
    db.add_all([crit, cand])
    db.flush()
    resume = Resume(
        org_id=org.id, job_id=job.id, candidate_id=cand.id, file_hash=uuid.uuid4().hex * 2,
        original_filename="cv.pdf",
    )  # fmt: skip
    db.add(resume)
    db.flush()
    rows = {
        "organisation": org,
        "job": job,
        "criterion": crit,
        "candidate": cand,
        "resume": resume,
        "score": Score(org_id=org.id, candidate_id=cand.id, total=50.0, band="Possible"),
        "stage_history": StageHistory(org_id=org.id, candidate_id=cand.id, to_stage="new"),
        "note": Note(org_id=org.id, candidate_id=cand.id, body=f"secret note of {name}"),
        "queue": ProcessingQueue(org_id=org.id, resume_id=resume.id),
        "audit": AuditLog(org_id=org.id, action=f"seed.{name}"),
    }
    db.add_all([rows[k] for k in ("score", "stage_history", "note", "queue", "audit")])
    db.commit()
    return {"org": org, "users": users, **rows}


@pytest.fixture
def world(db) -> World:
    w = World()
    w.orgs["a"] = _populate_org(db, "alpha")
    w.orgs["b"] = _populate_org(db, "beta")
    return w


@pytest.fixture
def token_for(private_key):
    def _t(world: World, org: str, role: str) -> dict:
        user = world.orgs[org]["users"][role]
        return auth(make_token(private_key, user.auth_user_id, user.email))

    return _t
