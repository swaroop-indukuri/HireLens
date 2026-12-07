import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import audit
from app.config import Settings, get_settings
from app.db import get_db
from app.deps import CurrentUser, current_user
from app.models import Organisation, User
from app.security import Claims, get_claims

router = APIRouter(prefix="/auth", tags=["auth"])


class MeOut(BaseModel):
    registered: bool
    user_id: uuid.UUID | None = None
    org_id: uuid.UUID | None = None
    org_name: str | None = None
    role: str | None = None
    email: str | None = None
    is_demo: bool = False
    can_create_org: bool = False


class BootstrapIn(BaseModel):
    org_name: str = Field(min_length=2, max_length=200)


def _signup_open(db: Session, settings: Settings) -> bool:
    if settings.allow_org_signup:
        return True
    real_orgs = db.scalar(
        select(func.count()).select_from(Organisation).where(~Organisation.is_demo)
    )
    return real_orgs == 0


@router.get("/me", response_model=MeOut)
def me(
    claims: Claims = Depends(get_claims),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MeOut:
    try:
        auth_id = uuid.UUID(claims.sub)
    except ValueError as e:
        raise HTTPException(status_code=401, detail="Invalid token subject") from e
    row = db.execute(
        select(User, Organisation)
        .join(Organisation, Organisation.id == User.org_id)
        .where(User.auth_user_id == auth_id)
    ).first()
    if row is None:
        return MeOut(
            registered=False, email=claims.email, can_create_org=_signup_open(db, settings)
        )
    user, org = row
    return MeOut(
        registered=True,
        user_id=user.id,
        org_id=org.id,
        org_name=org.name,
        role=user.role,
        email=user.email,
        is_demo=org.is_demo,
    )


@router.post("/bootstrap", response_model=MeOut, status_code=201)
def bootstrap(
    body: BootstrapIn,
    claims: Claims = Depends(get_claims),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MeOut:
    """First sign-up: create the organisation and make the caller its admin."""
    try:
        auth_id = uuid.UUID(claims.sub)
    except ValueError as e:
        raise HTTPException(status_code=401, detail="Invalid token subject") from e
    if db.scalar(select(User.id).where(User.auth_user_id == auth_id)):
        raise HTTPException(status_code=409, detail="Account already belongs to an organisation")
    if not _signup_open(db, settings):
        raise HTTPException(status_code=403, detail="invite_required")

    org = Organisation(name=body.org_name.strip(), is_demo=False)
    db.add(org)
    db.flush()
    user = User(org_id=org.id, auth_user_id=auth_id, email=claims.email, role="admin")
    db.add(user)
    db.flush()
    audit.record(
        db, org_id=org.id, user_id=user.id, action="org.created", entity_type="organisation",
        entity_id=org.id,
    )  # fmt: skip
    try:
        db.commit()
    except IntegrityError as e:  # two simultaneous bootstraps for the same account
        db.rollback()
        detail = "Account already belongs to an organisation"
        raise HTTPException(status_code=409, detail=detail) from e
    return MeOut(
        registered=True, user_id=user.id, org_id=org.id, org_name=org.name, role="admin",
        email=user.email,
    )  # fmt: skip


@router.get("/whoami", response_model=dict)
def whoami(user: CurrentUser = Depends(current_user)) -> dict:
    return {"user_id": str(user.id), "org_id": str(user.org_id), "role": user.role}
