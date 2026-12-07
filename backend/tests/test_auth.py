import base64
import hashlib
import hmac
import json
import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from sqlalchemy import select

from app.models import AuditLog, Organisation, User

from .conftest import ISSUER, auth, make_token


def _b64(data: bytes) -> bytes:
    return base64.urlsafe_b64encode(data).rstrip(b"=")


def _hs256_token(claims: dict, secret: bytes) -> str:
    """Built by hand: PyJWT refuses to HMAC-sign with a PEM key, attackers do not."""
    header = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    payload = _b64(json.dumps({**claims, "exp": int(claims["exp"].timestamp())}).encode())
    signing_input = header + b"." + payload
    sig = hmac.new(secret, signing_input, hashlib.sha256).digest()
    return (signing_input + b"." + _b64(sig)).decode()


def bootstrap(client, token, name="Org") -> int:
    r = client.post("/auth/bootstrap", json={"org_name": name}, headers=auth(token))
    return r.status_code


def test_missing_and_malformed_authorization_header(client):
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Basic abc"}).status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Bearer"}).status_code == 401
    assert client.get("/auth/me", headers=auth("not.a.jwt")).status_code == 401


@pytest.mark.parametrize(
    "overrides",
    [
        {"exp": datetime.now(UTC) - timedelta(minutes=5)},  # expired
        {"aud": "anon"},  # wrong audience
        {"iss": "https://evil.example/auth/v1"},  # wrong issuer
    ],
)
def test_bad_claims_are_rejected(client, private_key, overrides):
    token = make_token(private_key, uuid.uuid4(), **overrides)
    assert client.get("/auth/me", headers=auth(token)).status_code == 401


def test_token_without_subject_is_rejected(client, private_key):
    claims = {
        "aud": "authenticated", "iss": ISSUER, "exp": datetime.now(UTC) + timedelta(hours=1),
    }  # fmt: skip
    token = jwt.encode(claims, private_key, algorithm="ES256")
    assert client.get("/auth/me", headers=auth(token)).status_code == 401


def test_token_signed_with_a_different_key_is_rejected(client):
    other = ec.generate_private_key(ec.SECP256R1())
    token = make_token(other, uuid.uuid4())
    assert client.get("/auth/me", headers=auth(token)).status_code == 401


def test_algorithm_confusion_attack_is_rejected(client, private_key):
    """HS256 token 'signed' with the public key bytes must not be accepted."""
    pub = private_key.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo)
    claims = {
        "sub": str(uuid.uuid4()), "aud": "authenticated", "iss": ISSUER,
        "exp": datetime.now(UTC) + timedelta(hours=1),
    }  # fmt: skip
    forged = _hs256_token(claims, pub)
    assert client.get("/auth/me", headers=auth(forged)).status_code == 401


def test_alg_none_is_rejected(client):
    claims = {
        "sub": str(uuid.uuid4()), "aud": "authenticated", "iss": ISSUER,
        "exp": datetime.now(UTC) + timedelta(hours=1),
    }  # fmt: skip
    unsigned = jwt.encode(claims, None, algorithm="none")
    assert client.get("/auth/me", headers=auth(unsigned)).status_code == 401


def test_me_for_new_account_is_unregistered(client, private_key):
    token = make_token(private_key, uuid.uuid4(), "new@example.com")
    r = client.get("/auth/me", headers=auth(token))
    assert r.status_code == 200
    body = r.json()
    assert body["registered"] is False and body["can_create_org"] is True
    assert body["email"] == "new@example.com"


def test_first_signup_creates_organisation_and_admin(client, private_key, db):
    sub = uuid.uuid4()
    token = make_token(private_key, sub, "boss@example.com")
    r = client.post("/auth/bootstrap", json={"org_name": "Acme Hiring"}, headers=auth(token))
    assert r.status_code == 201
    body = r.json()
    assert body["role"] == "admin" and body["org_name"] == "Acme Hiring"

    user = db.scalar(select(User).where(User.auth_user_id == sub))
    assert user.role == "admin" and str(user.org_id) == body["org_id"]
    audit = db.scalars(select(AuditLog).where(AuditLog.org_id == user.org_id)).all()
    assert [a.action for a in audit] == ["org.created"]

    me = client.get("/auth/me", headers=auth(token)).json()
    assert me["registered"] is True and me["role"] == "admin"


def test_bootstrap_twice_for_same_account_conflicts(client, private_key):
    token = make_token(private_key, uuid.uuid4())
    assert bootstrap(client, token, "One") == 201
    assert bootstrap(client, token, "Two") == 409


def test_second_signup_needs_an_invite_when_signup_is_closed(client, private_key, db):
    first = make_token(private_key, uuid.uuid4())
    assert bootstrap(client, first, "First") == 201
    second = make_token(private_key, uuid.uuid4(), "late@example.com")
    r = client.post("/auth/bootstrap", json={"org_name": "Second"}, headers=auth(second))
    assert r.status_code == 403 and r.json()["detail"] == "invite_required"
    assert client.get("/auth/me", headers=auth(second)).json()["can_create_org"] is False
    assert len(db.scalars(select(Organisation)).all()) == 1


def test_open_signup_lets_each_person_create_their_own_org(make_client, private_key, db):
    client = make_client(allow_org_signup=True)
    for name in ("One", "Two"):
        t = make_token(private_key, uuid.uuid4())
        assert bootstrap(client, t, name) == 201
    assert len(db.scalars(select(Organisation)).all()) == 2


def test_demo_org_does_not_count_as_the_first_organisation(client, private_key, db):
    db.add(Organisation(name="Demo", is_demo=True))
    db.commit()
    t = make_token(private_key, uuid.uuid4())
    assert bootstrap(client, t, "Real") == 201


def test_bootstrap_validates_org_name(client, private_key):
    t = make_token(private_key, uuid.uuid4())
    assert bootstrap(client, t, "x") == 422


def test_account_without_organisation_is_forbidden_on_data_routes(client, private_key):
    t = make_token(private_key, uuid.uuid4())
    r = client.get("/jobs", headers=auth(t))
    assert r.status_code == 403 and r.json()["detail"] == "no_organisation"
