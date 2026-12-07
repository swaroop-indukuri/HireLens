"""Recruiter screens: ranked table, candidate page, pipeline, compare, dashboard, export.

Scores are recomputed from stored ratings with the job's *current* weights on every request, so
a weight change re-ranks instantly and no AI call is needed. The system never rejects anyone:
only a person can move a candidate to Rejected or override a band.
"""

import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import audit, drafting, exports, filelinks, interview
from app.config import Settings, get_settings
from app.db import get_db
from app.deps import CurrentUser, current_user, require_writer
from app.models import (
    Candidate,
    Criterion,
    Job,
    Note,
    ProcessingQueue,
    Resume,
    Score,
    StageHistory,
    User,
)
from app.ranking import (
    BANDS,
    STAGES,
    Effective,
    band_of,
    display_name,
    effective_score,
    revealed,
)
from app.routers.jobs import get_llm
from app.routers.resumes import get_storage
from app.scoping import get_or_404, scoped_select
from app.screening.provider import LLMProvider
from app.screening.quotes import find_spans
from app.storage import Storage, StorageError

router = APIRouter(tags=["candidates"])
SEVERITY = {"info": 0, "warning": 1, "high": 2}
MAX_COMPARE = 4


# ---------- loading ----------


class Row:
    """One candidate with everything needed to show or export it."""

    def __init__(self, cand, score, resume, eff: Effective, job: Job):
        self.cand, self.score, self.resume, self.eff, self.job = cand, score, resume, eff, job
        self.shown = revealed(job, cand)
        self.name = display_name(job, cand)
        self.total = eff.result.total if eff.result else None
        self.ai_band = eff.result.band if eff.result else None
        self.band = band_of(cand, eff)
        self.flags = (score.flags if score else []) or []

    @property
    def top_severity(self) -> str | None:
        if not self.flags:
            return None
        return max(
            (f.get("severity", "info") for f in self.flags), key=lambda s: SEVERITY.get(s, 0)
        )

    def card(self) -> dict:
        res = self.eff.result
        return {
            "id": str(self.cand.id),
            "name": self.name,
            "revealed": self.shown,
            "stage": self.cand.stage,
            "total": self.total,
            "band": self.band,
            "ai_band": self.ai_band,
            "overridden": self.cand.override_band is not None,
            "tags": self.cand.tags or [],
            "unmet_must_haves": len(res.unmet_must_haves) if res else 0,
            "unclear_must_haves": len(res.unclear_must_haves) if res else 0,
            "flag_count": len(self.flags),
            "flag_severity": self.top_severity,
            "stale": self.eff.stale,
            "skills": ((self.score.profile or {}).get("skills") or [])[:4] if self.score else [],
            "filename": self.resume.original_filename if self.resume and self.shown else None,
            "created_at": self.cand.created_at.isoformat() if self.cand.created_at else None,
        }


def _criteria(db: Session, org_id: uuid.UUID, job_id: uuid.UUID) -> list[Criterion]:
    q = scoped_select(Criterion, org_id).where(Criterion.job_id == job_id)
    return list(db.scalars(q.order_by(Criterion.position, Criterion.name)))


def _rows(db: Session, user: CurrentUser, job: Job, criteria: list[Criterion]) -> list[Row]:
    cands = list(
        db.scalars(scoped_select(Candidate, user.org_id).where(Candidate.job_id == job.id))
    )
    ids = [c.id for c in cands]
    scores: dict[uuid.UUID, Score] = {}
    if ids:
        q = scoped_select(Score, user.org_id).where(Score.candidate_id.in_(ids))
        for s in db.scalars(q.order_by(Score.created_at)):
            scores[s.candidate_id] = s  # latest wins
    resumes: dict[uuid.UUID, Resume] = {}
    for r in db.scalars(scoped_select(Resume, user.org_id).where(Resume.job_id == job.id)):
        if r.candidate_id:
            resumes[r.candidate_id] = r
    return [
        Row(
            c, scores.get(c.id), resumes.get(c.id), effective_score(criteria, scores.get(c.id)), job
        )
        for c in cands
    ]


def _get_row(db: Session, user: CurrentUser, cand_id: uuid.UUID) -> tuple[Row, list[Criterion]]:
    cand = get_or_404(db, Candidate, cand_id, user.org_id)
    job = get_or_404(db, Job, cand.job_id, user.org_id)
    criteria = _criteria(db, user.org_id, job.id)
    score = db.scalar(
        scoped_select(Score, user.org_id)
        .where(Score.candidate_id == cand.id)
        .order_by(Score.created_at.desc())
    )
    resume = db.scalar(scoped_select(Resume, user.org_id).where(Resume.candidate_id == cand.id))
    return Row(cand, score, resume, effective_score(criteria, score), job), criteria


# ---------- ranked table ----------


@router.get("/jobs/{job_id}/candidates")
def list_candidates(
    job_id: uuid.UUID,
    q: str | None = Query(default=None, max_length=100),
    band: list[str] = Query(default=[]),
    stage: list[str] = Query(default=[]),
    tag: str | None = Query(default=None, max_length=30),
    min_score: float | None = Query(default=None, ge=0, le=100),
    max_score: float | None = Query(default=None, ge=0, le=100),
    must_have: Literal["unmet", "unclear", "all_met"] | None = None,
    flagged: bool | None = None,
    sort: Literal["score", "name", "stage", "newest"] = "score",
    order: Literal["asc", "desc"] = "desc",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    user: CurrentUser = Depends(current_user),
    db: Session = Depends(get_db),
):
    job = get_or_404(db, Job, job_id, user.org_id)
    rows = _rows(db, user, job, _criteria(db, user.org_id, job.id))

    if q and q.strip():
        needle = q.strip().casefold()
        like = "%" + needle.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        text_hits = set(
            db.scalars(
                select(Resume.candidate_id).where(
                    Resume.org_id == user.org_id,
                    Resume.job_id == job.id,
                    func.lower(Resume.text_redacted).like(like, escape="\\"),
                )
            )
        )

        def matches(r: Row) -> bool:
            hay = [
                *(r.cand.tags or []),
                *((r.score.profile or {}).get("skills") or [] if r.score else []),
            ]
            if r.shown:  # names, contact and file names are searchable only when visible
                c = r.cand.contact or {}
                hay += [
                    r.name,
                    c.get("email") or "",
                    c.get("phone") or "",
                    r.resume.original_filename if r.resume else "",
                ]
            return r.cand.id in text_hits or any(needle in str(h).casefold() for h in hay)

        rows = [r for r in rows if matches(r)]
    if band:
        rows = [r for r in rows if r.band in band]
    if stage:
        rows = [r for r in rows if r.cand.stage in stage]
    if tag:
        rows = [r for r in rows if tag.casefold() in [t.casefold() for t in r.cand.tags or []]]
    if min_score is not None:
        rows = [r for r in rows if r.total is not None and r.total >= min_score]
    if max_score is not None:
        rows = [r for r in rows if r.total is not None and r.total <= max_score]
    if must_have:

        def ok(r: Row) -> bool:
            res = r.eff.result
            if res is None:
                return False
            if must_have == "unmet":
                return bool(res.unmet_must_haves)
            if must_have == "unclear":
                return bool(res.unclear_must_haves)
            return not res.unmet_must_haves and not res.unclear_must_haves

        rows = [r for r in rows if ok(r)]
    if flagged is not None:
        rows = [r for r in rows if bool(r.flags) == flagged]

    reverse = order == "desc"
    if sort == "name" and job.blind_mode:
        sort = "score"  # sorting by name would reveal identities in blind mode
    keys = {
        "score": lambda r: (r.total is None, -(r.total or 0) if reverse else (r.total or 0)),
        "name": lambda r: r.name.casefold(),
        "stage": lambda r: STAGES.index(r.cand.stage),
        "newest": lambda r: r.cand.created_at or datetime.min.replace(tzinfo=UTC),
    }
    if sort == "score":
        rows.sort(key=keys["score"])
    else:
        rows.sort(key=keys[sort], reverse=reverse)
    total = len(rows)
    start = (page - 1) * page_size
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": max(1, -(-total // page_size)),
        "blind_mode": job.blind_mode,
        "items": [r.card() for r in rows[start : start + page_size]],
    }


# ---------- candidate page ----------


@router.get("/candidates/{candidate_id}")
def get_candidate(
    candidate_id: uuid.UUID,
    user: CurrentUser = Depends(current_user),
    db: Session = Depends(get_db),
):
    row, criteria = _get_row(db, user, candidate_id)
    res = row.eff.result
    by_id = {c.criterion_id: c for c in res.criteria} if res else {}
    text = (row.resume.text_redacted if row.resume else None) or ""
    breakdown, highlights = [], []
    for c in criteria:
        cid = str(c.id)
        stored = row.eff.ratings.get(cid)
        eff = by_id.get(cid)
        ev = []
        for e in stored.evidence if stored else ():
            spans = find_spans(text, e.quote) if (e.verified and text) else []
            ev.append({"quote": e.quote, "verified": e.verified, "spans": spans})
            highlights += [{"start": s, "end": t, "criterion_id": cid} for s, t in spans]
        breakdown.append(
            {
                "criterion_id": cid,
                "name": c.name,
                "type": c.type,
                "weight": c.weight,
                "must_have": c.must_have,
                "description": c.description,
                "rating": stored.rating if stored else None,
                "effective_rating": eff.effective_rating if eff else None,
                "must_have_status": eff.must_have_status if eff else None,
                "points": round(eff.points, 1) if eff else None,
                "flags": eff.flags if eff else [],
                "evidence": ev,
            }
        )
    notes = db.execute(
        select(Note, User.email)
        .outerjoin(User, (User.org_id == Note.org_id) & (User.id == Note.author_id))
        .where(Note.org_id == user.org_id, Note.candidate_id == row.cand.id)
        .order_by(Note.created_at.desc())
    ).all()
    history = db.scalars(
        scoped_select(StageHistory, user.org_id)
        .where(StageHistory.candidate_id == row.cand.id)
        .order_by(StageHistory.created_at)
    ).all()
    c = row.cand
    return {
        **row.card(),
        "job_id": str(row.job.id),
        "job_title": row.job.title,
        "blind_mode": row.job.blind_mode,
        "contact": (c.contact or {}) if row.shown else None,
        "profile": (row.score.profile if row.score else {}) or {},
        "flags": row.flags,
        "criteria": breakdown,
        "unmet_must_haves": [str(i) for i in (res.unmet_must_haves if res else [])],
        "unclear_must_haves": [str(i) for i in (res.unclear_must_haves if res else [])],
        "override": (
            {
                "band": c.override_band,
                "reason": c.override_reason,
                "at": c.override_at.isoformat() if c.override_at else None,
            }
            if c.override_band
            else None
        ),
        "resume": {
            "text": text,
            "highlights": highlights,
            "can_download": bool(row.resume and row.resume.storage_path and row.shown),
        },
        "notes": [
            {
                "id": str(n.id),
                "body": n.body,
                "author": email,
                "created_at": n.created_at.isoformat(),
            }
            for n, email in notes
        ],
        "history": [
            {
                "from": h.from_stage,
                "to": h.to_stage,
                "reason": h.reason,
                "at": h.created_at.isoformat() if h.created_at else None,
            }
            for h in history
        ],
        "interview_questions": c.interview_questions,
    }


# ---------- decisions (a person decides; the system never rejects) ----------


class StageIn(BaseModel):
    stage: Literal["new", "shortlisted", "interview", "offer", "hired", "rejected"]
    reason: str | None = Field(default=None, max_length=500)


@router.post("/candidates/{candidate_id}/stage")
def set_stage(
    candidate_id: uuid.UUID,
    body: StageIn,
    user: CurrentUser = Depends(require_writer),
    db: Session = Depends(get_db),
):
    c = get_or_404(db, Candidate, candidate_id, user.org_id)
    if body.stage != c.stage:
        db.add(
            StageHistory(
                org_id=user.org_id, candidate_id=c.id, from_stage=c.stage, to_stage=body.stage,
                changed_by=user.id, reason=(body.reason or "").strip() or None,
            )
        )  # fmt: skip
        audit.record(
            db, org_id=user.org_id, user_id=user.id, action="candidate.stage",
            entity_type="candidate", entity_id=c.id, detail={"from": c.stage, "to": body.stage},
        )  # fmt: skip
        c.stage = body.stage
        db.commit()
    return {"stage": c.stage}


class TagsIn(BaseModel):
    tags: list[str] = Field(max_length=10)

    @field_validator("tags")
    @classmethod
    def _clean(cls, v: list[str]) -> list[str]:
        out: list[str] = []
        for t in v:
            t = " ".join(t.split()).lower()
            if not t or len(t) > 30:
                raise ValueError("tags must be 1-30 characters")
            if t not in out:
                out.append(t)
        return out


@router.put("/candidates/{candidate_id}/tags")
def set_tags(
    candidate_id: uuid.UUID,
    body: TagsIn,
    user: CurrentUser = Depends(require_writer),
    db: Session = Depends(get_db),
):
    c = get_or_404(db, Candidate, candidate_id, user.org_id)
    c.tags = body.tags
    db.commit()
    return {"tags": c.tags}


class NoteIn(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


@router.post("/candidates/{candidate_id}/notes", status_code=201)
def add_note(
    candidate_id: uuid.UUID,
    body: NoteIn,
    user: CurrentUser = Depends(require_writer),
    db: Session = Depends(get_db),
):
    c = get_or_404(db, Candidate, candidate_id, user.org_id)
    note = Note(org_id=user.org_id, candidate_id=c.id, author_id=user.id, body=body.body.strip())
    db.add(note)
    db.commit()
    return {"id": str(note.id), "body": note.body, "author": user.email,
            "created_at": note.created_at.isoformat()}  # fmt: skip


class OverrideIn(BaseModel):
    band: Literal["Strong", "Possible", "Not yet matched", "Review"]
    reason: str = Field(min_length=10, max_length=1000)

    @field_validator("reason")
    @classmethod
    def _real_reason(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 10:
            raise ValueError("Give a reason of at least 10 characters.")
        return v


@router.post("/candidates/{candidate_id}/override")
def set_override(
    candidate_id: uuid.UUID,
    body: OverrideIn,
    user: CurrentUser = Depends(require_writer),
    db: Session = Depends(get_db),
):
    c = get_or_404(db, Candidate, candidate_id, user.org_id)
    audit.record(
        db, org_id=user.org_id, user_id=user.id, action="candidate.override",
        entity_type="candidate", entity_id=c.id,
        detail={"from": c.override_band, "to": body.band, "reason": body.reason},
    )  # fmt: skip
    c.override_band, c.override_reason = body.band, body.reason
    c.override_by, c.override_at = user.id, datetime.now(UTC)
    db.commit()
    return {"band": c.override_band, "reason": c.override_reason}


@router.delete("/candidates/{candidate_id}/override", status_code=204)
def clear_override(
    candidate_id: uuid.UUID,
    user: CurrentUser = Depends(require_writer),
    db: Session = Depends(get_db),
):
    c = get_or_404(db, Candidate, candidate_id, user.org_id)
    if c.override_band:
        audit.record(
            db, org_id=user.org_id, user_id=user.id, action="candidate.override_cleared",
            entity_type="candidate", entity_id=c.id, detail={"was": c.override_band},
        )  # fmt: skip
        c.override_band = c.override_reason = c.override_by = c.override_at = None
        db.commit()


# ---------- original file (short-lived link; blind mode withholds it until shortlisted) ----------


@router.get("/candidates/{candidate_id}/file-link")
def file_link(
    candidate_id: uuid.UUID,
    user: CurrentUser = Depends(current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    row, _ = _get_row(db, user, candidate_id)
    if not row.shown:
        raise HTTPException(
            status_code=403, detail="Blind mode: the original file opens once shortlisted."
        )
    if not row.resume or not row.resume.storage_path:
        raise HTTPException(status_code=404, detail="No file stored for this candidate.")
    token = filelinks.make_token(
        row.resume.storage_path, settings.file_link_secret, settings.file_link_seconds,
        row.resume.original_filename,
    )  # fmt: skip
    audit.record(
        db, org_id=user.org_id, user_id=user.id, action="candidate.file_link",
        entity_type="candidate", entity_id=row.cand.id,
    )  # fmt: skip
    db.commit()
    return {"url": f"/files/{token}", "expires_in": settings.file_link_seconds}


@router.get("/files/{token}")
def download(
    token: str,
    settings: Settings = Depends(get_settings),
    storage: Storage = Depends(get_storage),
):
    """Opened from a link made above. The token (not a login) authorises it, for ~2 minutes."""
    info = filelinks.read_token(token, settings.file_link_secret)
    if info is None:
        raise HTTPException(
            status_code=410, detail="This link has expired. Open the candidate again."
        )
    try:
        data = storage.get(info["path"])
    except StorageError as e:
        raise HTTPException(status_code=404, detail="File not found") from e
    name = "".join(ch for ch in info["filename"] if ch.isalnum() or ch in " ._-") or "resume"
    ctype = "application/pdf" if name.lower().endswith(".pdf") else "application/octet-stream"
    return Response(
        content=data,
        media_type=ctype,
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


# ---------- interview questions (on demand, one AI call) ----------


@router.post("/candidates/{candidate_id}/interview-questions")
def interview_questions(
    candidate_id: uuid.UUID,
    refresh: bool = False,
    user: CurrentUser = Depends(require_writer),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    provider: LLMProvider = Depends(get_llm),
):
    row, criteria = _get_row(db, user, candidate_id)
    if row.cand.interview_questions and not refresh:
        return {"questions": row.cand.interview_questions, "from_cache": True}
    if row.eff.result is None:
        raise HTTPException(status_code=409, detail="This candidate has not been scored yet.")
    by_id = {c.criterion_id: c for c in row.eff.result.criteria}
    rows = [
        {
            "name": c.name,
            "description": c.description,
            "must_have": c.must_have,
            "rating": by_id[str(c.id)].effective_rating,
            "status": by_id[str(c.id)].must_have_status,
        }
        for c in criteria
    ]
    try:
        qs = interview.generate(
            db=db, provider=provider, settings=settings, job_title=row.job.title, rows=rows
        )
    except drafting.DailyLimitHit as e:
        raise HTTPException(
            status_code=429,
            detail={"code": "daily_limit", "message": "The daily AI limit is reached.",
                    "resume_at": e.resume_at.isoformat()},
        ) from e  # fmt: skip
    except drafting.AIUnavailable as e:
        raise HTTPException(status_code=502, detail={"code": "ai_failed", "message": str(e)}) from e
    row.cand.interview_questions = qs
    db.commit()
    return {"questions": qs, "from_cache": False}


# ---------- compare ----------


@router.get("/jobs/{job_id}/compare")
def compare(
    job_id: uuid.UUID,
    ids: list[uuid.UUID] = Query(...),
    user: CurrentUser = Depends(current_user),
    db: Session = Depends(get_db),
):
    if not 2 <= len(set(ids)) <= MAX_COMPARE:
        raise HTTPException(
            status_code=422, detail=f"Pick 2 to {MAX_COMPARE} candidates to compare."
        )
    job = get_or_404(db, Job, job_id, user.org_id)
    criteria = _criteria(db, user.org_id, job.id)
    wanted = set(ids)
    rows = [r for r in _rows(db, user, job, criteria) if r.cand.id in wanted]
    if len(rows) != len(wanted):
        raise HTTPException(status_code=404, detail="Not found")
    order = {i: n for n, i in enumerate(ids)}
    rows.sort(key=lambda r: order[r.cand.id])
    out = []
    for c in criteria:
        cells = []
        for r in rows:
            res = r.eff.result
            cs = (
                next((x for x in res.criteria if x.criterion_id == str(c.id)), None)
                if res
                else None
            )
            stored = r.eff.ratings.get(str(c.id))
            quote = next((e.quote for e in stored.evidence if e.verified), None) if stored else None
            cells.append(
                {
                    "candidate_id": str(r.cand.id),
                    "effective_rating": cs.effective_rating if cs else None,
                    "must_have_status": cs.must_have_status if cs else None,
                    "quote": quote,
                }
            )
        out.append(
            {
                "criterion_id": str(c.id),
                "name": c.name,
                "weight": c.weight,
                "must_have": c.must_have,
                "cells": cells,
            }  # fmt: skip
        )
    return {"candidates": [r.card() for r in rows], "criteria": out}


# ---------- pipeline board ----------


@router.get("/jobs/{job_id}/board")
def board(
    job_id: uuid.UUID, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)
):
    job = get_or_404(db, Job, job_id, user.org_id)
    rows = _rows(db, user, job, _criteria(db, user.org_id, job.id))
    rows.sort(key=lambda r: (r.total is None, -(r.total or 0)))
    return {
        "blind_mode": job.blind_mode,
        "stages": {s: [r.card() for r in rows if r.cand.stage == s] for s in STAGES},
    }


# ---------- dashboard ----------


@router.get("/jobs/{job_id}/dashboard")
def dashboard(
    job_id: uuid.UUID, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)
):
    job = get_or_404(db, Job, job_id, user.org_id)
    rows = _rows(db, user, job, _criteria(db, user.org_id, job.id))
    scored = [r for r in rows if r.total is not None]
    queue = dict(
        db.execute(
            select(ProcessingQueue.status, func.count())
            .join(
                Resume,
                (Resume.org_id == ProcessingQueue.org_id)
                & (Resume.id == ProcessingQueue.resume_id),
            )
            .where(ProcessingQueue.org_id == user.org_id, Resume.job_id == job.id)
            .group_by(ProcessingQueue.status)
        ).all()
    )
    top = sorted(scored, key=lambda r: -(r.total or 0))[:5]
    return {
        "candidates": len(rows),
        "average_score": round(sum(r.total for r in scored) / len(scored), 1) if scored else None,
        "by_band": {b: sum(1 for r in rows if r.band == b) for b in BANDS},
        "by_stage": {s: sum(1 for r in rows if r.cand.stage == s) for s in STAGES},
        "flagged": sum(1 for r in rows if r.flags),
        "needs_review": sum(1 for r in rows if r.band == "Review"),
        "overridden": sum(1 for r in rows if r.cand.override_band),
        "processing": {
            s: queue.get(s, 0)
            for s in ("queued", "running", "done", "failed", "needs_attention", "paused")
        },
        "top": [r.card() for r in top],
        "blind_mode": job.blind_mode,
    }


# ---------- blind mode ----------


class BlindIn(BaseModel):
    blind_mode: bool


@router.put("/jobs/{job_id}/blind")
def set_blind(
    job_id: uuid.UUID,
    body: BlindIn,
    user: CurrentUser = Depends(require_writer),
    db: Session = Depends(get_db),
):
    job = get_or_404(db, Job, job_id, user.org_id)
    job.blind_mode = body.blind_mode
    audit.record(
        db, org_id=user.org_id, user_id=user.id, action="job.blind_mode", entity_type="job",
        entity_id=job.id, detail={"blind_mode": body.blind_mode},
    )  # fmt: skip
    db.commit()
    return {"blind_mode": job.blind_mode}


# ---------- export ----------


@router.get("/jobs/{job_id}/export")
def export(
    job_id: uuid.UUID,
    format: Literal["csv", "xlsx"] = "csv",
    stage: list[str] = Query(default=[]),
    band: list[str] = Query(default=[]),
    user: CurrentUser = Depends(current_user),
    db: Session = Depends(get_db),
):
    job = get_or_404(db, Job, job_id, user.org_id)
    criteria = _criteria(db, user.org_id, job.id)
    rows = [r for r in _rows(db, user, job, criteria) if r.total is not None]
    if stage:
        rows = [r for r in rows if r.cand.stage in stage]
    if band:
        rows = [r for r in rows if r.band in band]
    rows.sort(key=lambda r: -(r.total or 0))

    header = [
        "Rank", "Name", "Email", "Phone", "Stage", "Score", "Band", "Manual band", "Manual reason",
        "Must-haves not met", "Must-haves unclear", "Flags", "Tags", *[c.name for c in criteria],
    ]  # fmt: skip
    sheet1, sheet2 = [], []
    for rank, r in enumerate(rows, 1):
        contact = (r.cand.contact or {}) if r.shown else {}
        res = r.eff.result
        by = {x.criterion_id: x for x in res.criteria}
        sheet1.append(
            [
                rank, r.name, contact.get("email") or "", contact.get("phone") or "",
                r.cand.stage, r.total, r.ai_band, r.cand.override_band or "",
                r.cand.override_reason or "",
                len(res.unmet_must_haves),
                len(res.unclear_must_haves),
                "; ".join(f"{f.get('kind')}: {f.get('detail')}" for f in r.flags),
                ", ".join(r.cand.tags or []),
                *[by[str(c.id)].effective_rating for c in criteria],
            ]
        )  # fmt: skip
        for c in criteria:
            x = by[str(c.id)]
            stored = r.eff.ratings.get(str(c.id))
            quote = next((e.quote for e in stored.evidence if e.verified), "") if stored else ""
            sheet2.append(
                [rank, r.name, c.name, c.weight, "yes" if c.must_have else "no",
                 x.effective_rating, x.must_have_status or "", round(x.points, 1), quote]
            )  # fmt: skip
    audit.record(
        db, org_id=user.org_id, user_id=user.id, action="job.export", entity_type="job",
        entity_id=job.id, detail={"format": format, "rows": len(rows)},
    )  # fmt: skip
    db.commit()
    stem = "".join(ch if ch.isalnum() else "_" for ch in job.title)[:40] or "candidates"
    if format == "csv":
        content, ctype = exports.to_csv(header, sheet1), "text/csv; charset=utf-8"
    else:
        detail_head = ["Rank", "Name", "Criterion", "Weight", "Must-have", "Rating (0-4)",
                       "Must-have status", "Points", "Evidence quote"]  # fmt: skip
        content = exports.to_xlsx(
            {"Candidates": (header, sheet1), "Criteria detail": (detail_head, sheet2)}
        )
        ctype = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return Response(
        content=content,
        media_type=ctype,
        headers={"Content-Disposition": f'attachment; filename="{stem}.{format}"'},
    )
