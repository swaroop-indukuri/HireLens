"""Request-level dependencies: who is calling, and what may they do."""

import uuid
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Organisation, User
from app.security import Claims, get_claims

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


@dataclass(frozen=True)
class CurrentUser:
    id: uuid.UUID
    org_id: uuid.UUID
    role: str
    email: str | None
    is_demo: bool


def current_user(
    request: Request,
    claims: Claims = Depends(get_claims),
    db: Session = Depends(get_db),
) -> CurrentUser:
    """The signed-in user. org_id always comes from our own users table, never from the client."""
    try:
        auth_id = uuid.UUID(claims.sub)
    except ValueError as e:
        raise HTTPException(status_code=401, detail="Invalid token subject") from e
    row = db.execute(
        select(User, Organisation.is_demo)
        .join(Organisation, Organisation.id == User.org_id)
        .where(User.auth_user_id == auth_id)
    ).first()
    if row is None:
        raise HTTPException(status_code=403, detail="no_organisation")
    user, is_demo = row
    if is_demo and request.method not in SAFE_METHODS:
        raise HTTPException(status_code=403, detail="The demo organisation is read-only")
    return CurrentUser(user.id, user.org_id, user.role, user.email, bool(is_demo))


def require_roles(*roles: str):
    def check(user: CurrentUser = Depends(current_user)) -> CurrentUser:
        if user.role not in roles:
            raise HTTPException(status_code=403, detail="Not allowed for your role")
        return user

    return check


require_admin = require_roles("admin")
require_writer = require_roles("admin", "recruiter")
