"""The only way application code should read tenant data.

Every query takes the caller's org_id, so "forgot the filter" cannot happen by accident.
"""

import uuid

from fastapi import HTTPException
from sqlalchemy import Select, select
from sqlalchemy.orm import Session


def scoped_select[T](model: type[T], org_id: uuid.UUID) -> Select[tuple[T]]:
    return select(model).where(model.org_id == org_id)  # type: ignore[attr-defined]


def get_or_404[T](db: Session, model: type[T], obj_id: uuid.UUID, org_id: uuid.UUID) -> T:
    """Fetch by id inside the caller's organisation; other orgs' rows look like "not found"."""
    query = scoped_select(model, org_id).where(model.id == obj_id)  # type: ignore[attr-defined]
    row = db.scalar(query)
    if row is None:
        raise HTTPException(status_code=404, detail="Not found")
    return row
