import pytest

from app.models import Job, Organisation

from .conftest import _populate_org, auth, make_token


@pytest.mark.parametrize(
    ("role", "allowed"), [("admin", True), ("recruiter", True), ("viewer", False)]
)
def test_only_admin_and_recruiter_can_write_jobs(client, world, token_for, role, allowed):
    h = token_for(world, "a", role)
    created = client.post("/jobs", json={"title": "Some role"}, headers=h)
    assert created.status_code == (201 if allowed else 403)
    mine = world.orgs["a"]["job"].id
    assert client.put(f"/jobs/{mine}", json={"title": "Edited"}, headers=h).status_code == (
        200 if allowed else 403
    )


def test_viewer_can_read_but_not_delete(client, world, token_for, db):
    h = token_for(world, "a", "viewer")
    assert client.get("/jobs", headers=h).status_code == 200
    assert client.delete(f"/jobs/{world.orgs['a']['job'].id}", headers=h).status_code == 403
    assert db.get(Job, world.orgs["a"]["job"].id) is not None


@pytest.mark.parametrize("role", ["recruiter", "viewer"])
@pytest.mark.parametrize("path", ["/org/users", "/audit"])
def test_admin_only_endpoints(client, world, token_for, role, path):
    assert client.get(path, headers=token_for(world, "a", role)).status_code == 403
    assert client.get(path, headers=token_for(world, "a", "admin")).status_code == 200


def test_demo_organisation_is_read_only_even_for_its_admin(client, db, private_key):
    demo = _populate_org(db, "demo", is_demo=True)
    db.get(Organisation, demo["org"].id)
    admin = demo["users"]["admin"]
    h = auth(make_token(private_key, admin.auth_user_id))
    assert client.get("/jobs", headers=h).status_code == 200
    me = client.get("/auth/me", headers=h).json()
    assert me["is_demo"] is True
    for call in (
        lambda: client.post("/jobs", json={"title": "Nope nope"}, headers=h),
        lambda: client.put(f"/jobs/{demo['job'].id}", json={"title": "Nope"}, headers=h),
        lambda: client.delete(f"/jobs/{demo['job'].id}", headers=h),
    ):
        r = call()
        assert r.status_code == 403 and "read-only" in r.json()["detail"]
    assert db.get(Job, demo["job"].id) is not None


def test_demo_data_is_invisible_to_other_orgs(client, db, world, token_for):
    _populate_org(db, "demo", is_demo=True)
    jobs = client.get("/jobs", headers=token_for(world, "a", "admin")).json()
    titles = [j["title"] for j in jobs]
    assert titles == ["alpha job"]
