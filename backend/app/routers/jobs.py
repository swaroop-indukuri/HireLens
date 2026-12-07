"""Minimal jobs API. Step 3 adds criteria, templates and AI drafting."""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app import audit
from app.db import get_db
from app.deps import CurrentUser, current_user, require_writer
from app.models import Job
from app.scoping import get_or_404, scoped_select

router = APIRouter(prefix="/jobs", tags=["jobs"])


class JobIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    category: str | None = Field(default=None, max_length=100)
    description: str = Field(default="", max_length=20000)


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    title: str
    category: str | None
    description: str
    status: str
    blind_mode: bool
    created_at: datetime


@router.get("", response_model=list[JobOut])
def list_jobs(user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    return db.scalars(scoped_select(Job, user.org_id).order_by(desc(Job.created_at))).all()


@router.post("", response_model=JobOut, status_code=201)
def create_job(
    body: JobIn, user: CurrentUser = Depends(require_writer), db: Session = Depends(get_db)
):
    job = Job(org_id=user.org_id, created_by=user.id, **body.model_dump())
    db.add(job)
    db.flush()
    audit.record(
        db, org_id=user.org_id, user_id=user.id, action="job.created", entity_type="job",
        entity_id=job.id,
    )  # fmt: skip
    db.commit()
    return job


@router.get("/{job_id}", response_model=JobOut)
def get_job(
    job_id: uuid.UUID, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)
):
    return get_or_404(db, Job, job_id, user.org_id)


@router.put("/{job_id}", response_model=JobOut)
def update_job(
    job_id: uuid.UUID,
    body: JobIn,
    user: CurrentUser = Depends(require_writer),
    db: Session = Depends(get_db),
):
    job = get_or_404(db, Job, job_id, user.org_id)
    for k, v in body.model_dump().items():
        setattr(job, k, v)
    audit.record(
        db, org_id=user.org_id, user_id=user.id, action="job.updated", entity_type="job",
        entity_id=job.id,
    )  # fmt: skip
    db.commit()
    return job


@router.delete("/{job_id}", status_code=204)
def delete_job(
    job_id: uuid.UUID, user: CurrentUser = Depends(require_writer), db: Session = Depends(get_db)
):
    job = get_or_404(db, Job, job_id, user.org_id)
    audit.record(
        db, org_id=user.org_id, user_id=user.id, action="job.deleted", entity_type="job",
        entity_id=job.id, detail={"title": job.title},
    )  # fmt: skip
    db.delete(job)
    db.commit()
