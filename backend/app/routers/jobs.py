"""Jobs, their criteria (the editable role profile), templates and AI drafting."""

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app import audit, drafting, protected, templates
from app.config import Settings, get_settings
from app.db import get_db
from app.deps import CurrentUser, current_user, require_writer
from app.models import Criterion, Job
from app.scoping import get_or_404, scoped_select
from app.screening.provider import LLMProvider
from app.screening.schema import CriterionType

router = APIRouter(tags=["jobs"])

MAX_CRITERIA = 30


def get_llm(settings: Settings = Depends(get_settings)) -> LLMProvider:
    """Overridden in tests with the Mock provider."""
    try:
        return drafting.get_provider(settings)
    except drafting.AIUnavailable as e:
        raise HTTPException(
            status_code=503, detail={"code": "ai_unavailable", "message": str(e)}
        ) from e


class CriterionIn(BaseModel):
    id: uuid.UUID | None = None  # present when editing an existing criterion
    name: str = Field(min_length=1, max_length=200)
    type: CriterionType = "skill"
    must_have: bool = False
    weight: int = Field(default=5, ge=1, le=10)
    description: str = Field(default="", max_length=1000)

    @field_validator("name", "description")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()

    @field_validator("name")
    @classmethod
    def _name_not_blank(cls, v: str) -> str:
        if not v:
            raise ValueError("name must not be blank")
        return v


class CriterionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    name: str
    type: str
    must_have: bool
    weight: int
    description: str
    position: int


class JobIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    category: str | None = Field(default=None, max_length=100)
    description: str = Field(default="", max_length=20000)


class JobCreate(JobIn):
    criteria: list[CriterionIn] = Field(default_factory=list, max_length=MAX_CRITERIA)
    # Must be true to save criteria that trigger a protected-attribute warning.
    acknowledge_protected: bool = False


class CriteriaReplace(BaseModel):
    criteria: list[CriterionIn] = Field(max_length=MAX_CRITERIA)
    acknowledge_protected: bool = False


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    title: str
    category: str | None
    description: str
    status: str
    blind_mode: bool
    created_at: datetime


class JobDetail(JobOut):
    criteria: list[CriterionOut]


class JobListItem(JobOut):
    criteria_count: int


class CheckRequest(BaseModel):
    criteria: list[CriterionIn] = Field(max_length=MAX_CRITERIA)


class DraftRequest(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    category: str | None = Field(default=None, max_length=100)
    description: str = Field(min_length=20, max_length=20000)


def _warnings(items: list[CriterionIn]) -> list[dict]:
    return protected.check_criteria([(c.name, c.description) for c in items])


def _require_ack(items: list[CriterionIn], acknowledged: bool) -> list[dict]:
    warnings = _warnings(items)
    if warnings and not acknowledged:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "protected_attribute",
                "message": "Some criteria refer to a protected attribute. Edit them, or "
                "acknowledge to save anyway. HireLens never scores on these attributes.",
                "warnings": warnings,
            },
        )
    return warnings


def _criteria_of(db: Session, org_id: uuid.UUID, job_id: uuid.UUID) -> list[Criterion]:
    q = scoped_select(Criterion, org_id).where(Criterion.job_id == job_id)
    return list(db.scalars(q.order_by(Criterion.position, Criterion.name)))


def _detail(db: Session, job: Job, org_id: uuid.UUID) -> JobDetail:
    return JobDetail(
        **JobOut.model_validate(job).model_dump(),
        criteria=[CriterionOut.model_validate(c) for c in _criteria_of(db, org_id, job.id)],
    )


def _replace_criteria(db: Session, user: CurrentUser, job: Job, items: list[CriterionIn]) -> None:
    """Make the job's criteria match `items`, keeping the id of any criterion that is edited
    (so earlier scores can still point at it). Anything omitted is removed."""
    existing = {c.id: c for c in _criteria_of(db, user.org_id, job.id)}
    for it in items:
        if it.id is not None and it.id not in existing:
            raise HTTPException(status_code=422, detail=f"Unknown criterion id {it.id}")
    kept = {it.id for it in items if it.id is not None}
    for cid, row in existing.items():
        if cid not in kept:
            db.delete(row)
    for position, it in enumerate(items):
        fields = {
            "name": it.name, "type": it.type, "must_have": it.must_have,
            "weight": it.weight, "description": it.description, "position": position,
        }  # fmt: skip
        if it.id is not None:
            for k, v in fields.items():
                setattr(existing[it.id], k, v)
        else:
            db.add(Criterion(org_id=user.org_id, job_id=job.id, **fields))
    db.flush()


# ---------- templates, checks, AI drafting ----------


@router.get("/templates")
def get_templates(_: CurrentUser = Depends(current_user)):
    return templates.list_templates()


@router.post("/criteria/check")
def check_criteria(body: CheckRequest, _: CurrentUser = Depends(current_user)):
    return {"warnings": _warnings(body.criteria)}


@router.get("/ai/usage")
def ai_usage(
    _: CurrentUser = Depends(current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    return {
        "used": drafting.usage_today(db),
        "limit": settings.ai_daily_limit,
        "resets_at": drafting.next_reset().isoformat(),
    }


@router.post("/jobs/draft-criteria")
def draft_criteria(
    body: DraftRequest,
    user: CurrentUser = Depends(require_writer),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    provider: LLMProvider = Depends(get_llm),
):
    """Propose criteria from a pasted description. Nothing is saved: the user edits first."""
    try:
        items, cached = drafting.draft_criteria(
            db=db, provider=provider, settings=settings, org_id=user.org_id,
            title=body.title, category=body.category, description=body.description,
        )  # fmt: skip
    except drafting.DailyLimitHit as e:
        raise HTTPException(
            status_code=429,
            detail={
                "code": "daily_limit",
                "message": "The daily AI limit is reached. You can add criteria by hand or "
                "use a template now, or try again after the limit resets.",
                "resume_at": e.resume_at.isoformat(),
            },
        ) from e
    except drafting.AIUnavailable as e:
        raise HTTPException(status_code=502, detail={"code": "ai_failed", "message": str(e)}) from e
    parsed = [CriterionIn(**c) for c in items]
    return {"criteria": items, "warnings": _warnings(parsed), "from_cache": cached}


# ---------- jobs ----------


@router.get("/jobs", response_model=list[JobListItem])
def list_jobs(user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    counts = dict(
        db.execute(
            select(Criterion.job_id, func.count())
            .where(Criterion.org_id == user.org_id)
            .group_by(Criterion.job_id)
        ).all()
    )
    jobs = db.scalars(scoped_select(Job, user.org_id).order_by(desc(Job.created_at))).all()
    return [
        JobListItem(**JobOut.model_validate(j).model_dump(), criteria_count=counts.get(j.id, 0))
        for j in jobs
    ]


@router.post("/jobs", response_model=JobDetail, status_code=201)
def create_job(
    body: JobCreate, user: CurrentUser = Depends(require_writer), db: Session = Depends(get_db)
):
    warnings = _require_ack(body.criteria, body.acknowledge_protected)
    job = Job(
        org_id=user.org_id, created_by=user.id, **body.model_dump(include=set(JobIn.model_fields))
    )
    db.add(job)
    db.flush()
    _replace_criteria(db, user, job, body.criteria)
    audit.record(
        db, org_id=user.org_id, user_id=user.id, action="job.created", entity_type="job",
        entity_id=job.id,
        detail={"criteria": len(body.criteria), "protected_acknowledged": bool(warnings)},
    )  # fmt: skip
    db.commit()
    return _detail(db, job, user.org_id)


@router.get("/jobs/{job_id}", response_model=JobDetail)
def get_job(
    job_id: uuid.UUID, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)
):
    return _detail(db, get_or_404(db, Job, job_id, user.org_id), user.org_id)


@router.put("/jobs/{job_id}", response_model=JobOut)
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


@router.put("/jobs/{job_id}/criteria", response_model=list[CriterionOut])
def replace_criteria(
    job_id: uuid.UUID,
    body: CriteriaReplace,
    user: CurrentUser = Depends(require_writer),
    db: Session = Depends(get_db),
):
    """Save the whole criteria list (edits, weight changes, additions, removals) at once."""
    job = get_or_404(db, Job, job_id, user.org_id)
    warnings = _require_ack(body.criteria, body.acknowledge_protected)
    _replace_criteria(db, user, job, body.criteria)
    audit.record(
        db, org_id=user.org_id, user_id=user.id, action="job.criteria_updated",
        entity_type="job", entity_id=job.id,
        detail={"criteria": len(body.criteria), "protected_acknowledged": bool(warnings)},
    )  # fmt: skip
    db.commit()
    return _criteria_of(db, user.org_id, job.id)


@router.delete("/jobs/{job_id}", status_code=204)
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
