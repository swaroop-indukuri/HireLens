import uuid
from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import CurrentUser, require_admin
from app.models import AuditLog, User
from app.scoping import scoped_select

router = APIRouter(tags=["organisation"])


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    email: str | None
    role: str
    created_at: datetime


class AuditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    user_id: uuid.UUID | None
    action: str
    entity_type: str | None
    entity_id: str | None
    detail: dict
    created_at: datetime


@router.get("/org/users", response_model=list[UserOut])
def list_users(user: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    return db.scalars(scoped_select(User, user.org_id).order_by(User.created_at)).all()


@router.get("/audit", response_model=list[AuditOut])
def list_audit(user: CurrentUser = Depends(require_admin), db: Session = Depends(get_db)):
    q = scoped_select(AuditLog, user.org_id).order_by(desc(AuditLog.created_at)).limit(200)
    return db.scalars(q).all()
