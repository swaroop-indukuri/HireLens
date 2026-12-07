"""Proof that one organisation cannot read or change another's data."""

import uuid

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models import (
    GLOBAL_TABLES,
    TENANT_MODELS,
    AuditLog,
    Base,
    Candidate,
    Criterion,
    Job,
    Organisation,
    Resume,
    User,
)
from app.scoping import get_or_404, scoped_select

# ---------- API level ----------


def test_job_list_contains_only_own_org(client, world, token_for):
    a = client.get("/jobs", headers=token_for(world, "a", "viewer")).json()
    b = client.get("/jobs", headers=token_for(world, "b", "viewer")).json()
    assert [j["title"] for j in a] == ["alpha job"]
    assert [j["title"] for j in b] == ["beta job"]


@pytest.mark.parametrize("role", ["admin", "recruiter", "viewer"])
def test_reading_another_orgs_job_is_not_found(client, world, token_for, role):
    other = world.orgs["b"]["job"].id
    r = client.get(f"/jobs/{other}", headers=token_for(world, "a", role))
    assert r.status_code == 404


def test_cannot_update_another_orgs_job(client, world, token_for, db):
    other = world.orgs["b"]["job"]
    r = client.put(
        f"/jobs/{other.id}", json={"title": "hijacked"}, headers=token_for(world, "a", "admin")
    )
    assert r.status_code == 404
    db.expire_all()
    assert db.get(Job, other.id).title == "beta job"


def test_cannot_delete_another_orgs_job(client, world, token_for, db):
    other = world.orgs["b"]["job"]
    r = client.delete(f"/jobs/{other.id}", headers=token_for(world, "a", "admin"))
    assert r.status_code == 404
    assert db.get(Job, other.id) is not None


def test_org_id_in_request_body_is_ignored(client, world, token_for, db):
    victim_org = world.orgs["b"]["org"].id
    r = client.post(
        "/jobs",
        json={"title": "Planted job", "org_id": str(victim_org)},
        headers=token_for(world, "a", "admin"),
    )
    assert r.status_code == 201
    job = db.get(Job, uuid.UUID(r.json()["id"]))
    assert job.org_id == world.orgs["a"]["org"].id


def test_org_id_in_query_string_is_ignored(client, world, token_for):
    victim_org = world.orgs["b"]["org"].id
    r = client.get(f"/jobs?org_id={victim_org}", headers=token_for(world, "a", "viewer"))
    assert [j["title"] for j in r.json()] == ["alpha job"]


def test_admin_lists_only_their_own_users(client, world, token_for):
    users = client.get("/org/users", headers=token_for(world, "a", "admin")).json()
    assert {u["email"] for u in users} == {
        "admin@alpha.test", "recruiter@alpha.test", "viewer@alpha.test",
    }  # fmt: skip


def test_audit_log_shows_only_own_org(client, world, token_for):
    rows = client.get("/audit", headers=token_for(world, "a", "admin")).json()
    assert [r["action"] for r in rows] == ["seed.alpha"]
    rows_b = client.get("/audit", headers=token_for(world, "b", "admin")).json()
    assert [r["action"] for r in rows_b] == ["seed.beta"]


def test_created_job_appears_in_audit_of_own_org_only(client, world, token_for):
    client.post("/jobs", json={"title": "New role"}, headers=token_for(world, "a", "recruiter"))
    a = {r["action"] for r in client.get("/audit", headers=token_for(world, "a", "admin")).json()}
    b = {r["action"] for r in client.get("/audit", headers=token_for(world, "b", "admin")).json()}
    assert "job.created" in a and "job.created" not in b


# ---------- query layer: every tenant table ----------


@pytest.mark.parametrize("model", TENANT_MODELS, ids=lambda m: m.__tablename__)
def test_scoped_select_returns_only_own_rows(db, world, model):
    a_org, b_org = world.orgs["a"]["org"].id, world.orgs["b"]["org"].id
    a_rows = db.scalars(scoped_select(model, a_org)).all()
    b_rows = db.scalars(scoped_select(model, b_org)).all()
    assert a_rows and b_rows, "the fixture must put rows in every tenant table"
    assert {r.org_id for r in a_rows} == {a_org}
    assert {r.org_id for r in b_rows} == {b_org}
    assert {r.id for r in a_rows}.isdisjoint({r.id for r in b_rows})


@pytest.mark.parametrize("model", TENANT_MODELS, ids=lambda m: m.__tablename__)
def test_get_or_404_never_crosses_organisations(db, world, model):
    a_org, b_org = world.orgs["a"]["org"].id, world.orgs["b"]["org"].id
    b_row = db.scalars(scoped_select(model, b_org)).first()
    with pytest.raises(HTTPException) as exc:
        get_or_404(db, model, b_row.id, a_org)
    assert exc.value.status_code == 404
    assert get_or_404(db, model, b_row.id, b_org).id == b_row.id


# ---------- schema level ----------


def test_every_table_except_global_ones_is_a_registered_tenant_model():
    tables = {t for t in Base.metadata.tables if t not in GLOBAL_TABLES}
    assert tables == {m.__tablename__ for m in TENANT_MODELS}


@pytest.mark.parametrize("model", TENANT_MODELS, ids=lambda m: m.__tablename__)
def test_every_tenant_table_has_a_required_org_id(model):
    col = model.__table__.c.org_id
    assert not col.nullable
    assert "organisations" in [fk.column.table.name for fk in col.foreign_keys]


def test_child_rows_cannot_point_at_another_orgs_parent(db, world):
    """Composite foreign keys make cross-org links impossible, even through buggy code."""
    a_org = world.orgs["a"]["org"].id
    b_job = world.orgs["b"]["job"].id
    db.add(Criterion(org_id=a_org, job_id=b_job, name="Smuggled", weight=1))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()

    b_cand = world.orgs["b"]["candidate"].id
    a_job = world.orgs["a"]["job"].id
    db.add(Resume(org_id=a_org, job_id=a_job, candidate_id=b_cand, file_hash="f" * 64,
                  original_filename="x.pdf"))  # fmt: skip
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_same_file_hash_is_allowed_in_different_orgs_but_not_twice_in_one_job(db, world):
    h = "a" * 64
    for key in ("a", "b"):
        o = world.orgs[key]
        db.add(Resume(org_id=o["org"].id, job_id=o["job"].id, file_hash=h, original_filename="x"))
    db.commit()
    o = world.orgs["a"]
    db.add(Resume(org_id=o["org"].id, job_id=o["job"].id, file_hash=h, original_filename="y"))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_deleting_an_org_removes_only_its_rows(db, world):
    b = world.orgs["b"]["org"]
    db.delete(b)
    db.commit()
    assert db.scalar(select(Organisation).where(Organisation.id == b.id)) is None
    a_org = world.orgs["a"]["org"].id
    assert db.scalars(scoped_select(Job, a_org)).all()
    assert db.scalars(scoped_select(Candidate, a_org)).all()
    assert not db.scalars(select(User).where(User.org_id == b.id)).all()
    assert not db.scalars(select(AuditLog).where(AuditLog.org_id == b.id)).all()


def test_new_org_starts_empty(db, world):
    org = Organisation(name="empty")
    db.add(org)
    db.commit()
    for model in TENANT_MODELS:
        assert db.scalars(scoped_select(model, org.id)).all() == []
