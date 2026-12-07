"""Bulk resume upload, processing progress and retry."""

import hashlib
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import audit
from app.config import Settings, get_settings
from app.db import get_db
from app.deps import CurrentUser, current_user, require_writer
from app.intake import ALLOWED, Limits, intake
from app.models import Criterion, Job, ProcessingQueue, Resume
from app.scoping import get_or_404
from app.storage import Storage, StorageError, build_storage

router = APIRouter(tags=["resumes"])

STATUSES = ("queued", "running", "done", "failed", "needs_attention", "paused")


def get_storage(settings: Settings = Depends(get_settings)) -> Storage:
    try:
        return build_storage(settings)
    except StorageError as e:
        raise HTTPException(status_code=503, detail=f"File storage is not configured: {e}") from e


def get_worker(request: Request):
    return getattr(request.app.state, "worker", None)


class Rejected(BaseModel):
    name: str
    reason: str


class UploadOut(BaseModel):
    accepted: int
    duplicates: list[str]
    rejected: list[Rejected]


class ResumeOut(BaseModel):
    id: uuid.UUID
    filename: str
    status: str
    attempts: int
    error: str | None
    candidate_id: uuid.UUID | None
    run_after: datetime | None


class ProgressOut(BaseModel):
    total: int
    counts: dict[str, int]
    finished: int  # done + failed + needs_attention
    percent: int
    paused_until: datetime | None
    active: bool  # something is still queued, running or paused


def _limits(s: Settings) -> Limits:
    return Limits(
        max_file_bytes=s.max_file_mb * 1_000_000,
        max_files=s.max_upload_files,
        max_zip_entries=s.max_zip_entries,
        max_zip_bytes=s.max_zip_uncompressed_mb * 1_000_000,
    )


async def _read_capped(f: UploadFile, cap: int) -> bytes:
    data = await f.read(cap + 1)
    return data


@router.post("/jobs/{job_id}/resumes", response_model=UploadOut, status_code=201)
async def upload_resumes(
    job_id: uuid.UUID,
    request: Request,
    files: list[UploadFile] = File(...),
    user: CurrentUser = Depends(require_writer),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    storage: Storage = Depends(get_storage),
    worker=Depends(get_worker),
):
    length = request.headers.get("content-length")
    if length and length.isdigit() and int(length) > settings.max_request_mb * 1_000_000:
        raise HTTPException(
            status_code=413, detail=f"Upload is larger than {settings.max_request_mb} MB"
        )
    job = get_or_404(db, Job, job_id, user.org_id)
    has_criteria = db.scalar(
        select(func.count())
        .select_from(Criterion)
        .where(Criterion.org_id == user.org_id, Criterion.job_id == job.id)
    )
    if not has_criteria:
        raise HTTPException(
            status_code=409, detail="Add criteria to this job before uploading resumes."
        )
    if len(files) > settings.max_upload_files:
        raise HTTPException(
            status_code=422, detail=f"At most {settings.max_upload_files} files per upload."
        )

    limits = _limits(settings)
    # ZIPs may be larger than a single resume, so allow them the whole-zip allowance.
    raw: list[tuple[str, bytes]] = []
    pre_rejected: list[Rejected] = []
    for f in files:
        name = f.filename or "file"
        is_zip = name.lower().endswith(".zip")
        cap = limits.max_zip_bytes if is_zip else limits.max_file_bytes
        data = await _read_capped(f, cap)
        if len(data) > cap:
            pre_rejected.append(Rejected(name=name, reason=f"larger than {cap // 1_000_000} MB"))
        else:
            raw.append((name, data))

    result = intake(raw, limits)
    rejected = pre_rejected + [Rejected(name=n, reason=r) for n, r in result.rejected]
    existing = set(
        db.scalars(
            select(Resume.file_hash).where(Resume.org_id == user.org_id, Resume.job_id == job.id)
        )
    )
    duplicates: list[str] = []
    accepted = 0
    for item in result.accepted:
        digest = hashlib.sha256(item.data).hexdigest()
        if digest in existing:
            duplicates.append(item.name)
            continue
        path = f"{user.org_id}/{job.id}/{digest}{item.ext}"
        try:
            storage.put(path, item.data, ALLOWED[item.ext])
        except StorageError:
            rejected.append(Rejected(name=item.name, reason="could not be saved, try again"))
            continue
        existing.add(digest)
        resume = Resume(
            org_id=user.org_id, job_id=job.id, file_hash=digest, storage_path=path,
            original_filename=item.name[:300], mime_type=ALLOWED[item.ext],
            size_bytes=len(item.data),
        )  # fmt: skip
        db.add(resume)
        db.flush()
        db.add(ProcessingQueue(org_id=user.org_id, resume_id=resume.id, status="queued"))
        accepted += 1
    audit.record(
        db, org_id=user.org_id, user_id=user.id, action="resumes.uploaded", entity_type="job",
        entity_id=job.id,
        detail={"accepted": accepted, "duplicates": len(duplicates), "rejected": len(rejected)},
    )  # fmt: skip
    db.commit()
    if accepted and worker is not None:
        worker.wake()
    return UploadOut(accepted=accepted, duplicates=duplicates, rejected=rejected)


@router.get("/jobs/{job_id}/resumes", response_model=list[ResumeOut])
def list_resumes(
    job_id: uuid.UUID, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)
):
    get_or_404(db, Job, job_id, user.org_id)
    rows = db.execute(
        select(Resume, ProcessingQueue)
        .join(
            ProcessingQueue,
            (ProcessingQueue.org_id == Resume.org_id) & (ProcessingQueue.resume_id == Resume.id),
        )
        .where(Resume.org_id == user.org_id, Resume.job_id == job_id)
        .order_by(Resume.created_at, Resume.original_filename)
    ).all()
    return [
        ResumeOut(
            id=r.id,
            filename=r.original_filename,
            status=q.status,
            attempts=q.attempts,
            error=q.last_error,
            candidate_id=r.candidate_id,
            run_after=q.run_after,
        )  # fmt: skip
        for r, q in rows
    ]


@router.get("/jobs/{job_id}/progress", response_model=ProgressOut)
def progress(
    job_id: uuid.UUID, user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)
):
    get_or_404(db, Job, job_id, user.org_id)
    base = (
        select(ProcessingQueue.status, func.count())
        .join(
            Resume,
            (Resume.org_id == ProcessingQueue.org_id) & (Resume.id == ProcessingQueue.resume_id),
        )
        .where(ProcessingQueue.org_id == user.org_id, Resume.job_id == job_id)
        .group_by(ProcessingQueue.status)
    )
    counts = {s: 0 for s in STATUSES}
    counts.update(dict(db.execute(base).all()))
    total = sum(counts.values())
    finished = counts["done"] + counts["failed"] + counts["needs_attention"]
    paused_until = db.scalar(
        select(func.min(ProcessingQueue.run_after))
        .join(
            Resume,
            (Resume.org_id == ProcessingQueue.org_id) & (Resume.id == ProcessingQueue.resume_id),
        )
        .where(
            ProcessingQueue.org_id == user.org_id,
            Resume.job_id == job_id,
            ProcessingQueue.status == "paused",
        )
    )
    if paused_until is not None and paused_until.tzinfo is None:
        paused_until = paused_until.replace(tzinfo=UTC)
    return ProgressOut(
        total=total,
        counts=counts,
        finished=finished,
        percent=round(100 * finished / total) if total else 0,
        paused_until=paused_until,
        active=bool(counts["queued"] or counts["running"] or counts["paused"]),
    )


@router.post("/resumes/{resume_id}/retry", status_code=202)
def retry(
    resume_id: uuid.UUID,
    user: CurrentUser = Depends(require_writer),
    db: Session = Depends(get_db),
    worker=Depends(get_worker),
):
    resume = get_or_404(db, Resume, resume_id, user.org_id)
    row = db.scalar(
        select(ProcessingQueue).where(
            ProcessingQueue.org_id == user.org_id, ProcessingQueue.resume_id == resume.id
        )
    )
    if row is None or row.status not in ("failed", "needs_attention"):
        raise HTTPException(
            status_code=409, detail="Only failed or needs-attention files can be retried."
        )
    row.status, row.attempts, row.last_error, row.run_after = "queued", 0, None, None
    db.commit()
    if worker is not None:
        worker.wake()
    return {"status": "queued"}
