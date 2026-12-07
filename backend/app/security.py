"""Verify Supabase Auth access tokens."""

from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import jwt
from fastapi import Depends, HTTPException, Request
from jwt import PyJWKClient

from app.config import Settings, get_settings

ALLOWED_ALGORITHMS = ["ES256", "RS256"]  # asymmetric only; never HS256 or "none"

KeyResolver = Callable[[str], Any]


@dataclass(frozen=True)
class Claims:
    sub: str
    email: str | None


class TokenVerifier:
    def __init__(self, settings: Settings, key_resolver: KeyResolver):
        self.settings = settings
        self.key_resolver = key_resolver

    def verify(self, token: str) -> Claims:
        try:
            key = self.key_resolver(token)
            data = jwt.decode(
                token,
                key,
                algorithms=ALLOWED_ALGORITHMS,
                audience=self.settings.jwt_audience,
                issuer=self.settings.jwt_issuer,
                options={"require": ["exp", "sub", "iss", "aud"]},
            )
        except Exception as e:  # any failure is simply "not authenticated"
            raise HTTPException(status_code=401, detail="Invalid or expired token") from e
        return Claims(sub=data["sub"], email=data.get("email"))


@lru_cache
def _jwks_client() -> PyJWKClient:
    return PyJWKClient(get_settings().jwks_url, cache_keys=True, lifespan=600)


def jwks_key_resolver(token: str) -> Any:
    return _jwks_client().get_signing_key_from_jwt(token).key


def get_verifier() -> TokenVerifier:
    return TokenVerifier(get_settings(), jwks_key_resolver)


def get_claims(request: Request, verifier: TokenVerifier = Depends(get_verifier)) -> Claims:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(status_code=401, detail="Missing bearer token")
    return verifier.verify(token.strip())
