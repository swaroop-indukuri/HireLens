"""The processing queue. Jobs live in the `processing_queue` table and are worked inside the
FastAPI process by one background thread (no Redis, Celery or separate worker).

Restart safety: rows are claimed by marking them `running`; on startup (and after
`queue_stuck_minutes`) any row stuck in `running` goes back to `queued`, so work resumes after
the free server sleeps or restarts. Several workers could run at once: claiming uses
FOR UPDATE SKIP LOCKED on Postgres.
"""

import logging
import threading
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.drafting import AIUnavailable, DailyLimitHit, get_provider, next_reset, reserve_call
from app.models import (
    Candidate,
    Criterion,
    Job,
    ProcessingQueue,
    Resume,
    Score,
    StageHistory,
)
from app.screening.engine import ScreeningError, screen_resume
from app.screening.hidden import ExtractedDocument, extract_docx, extract_pdf
from app.screening.provider import (
    DailyLimitReached,
    LLMProvider,
    MockProvider,
    ProviderError,
)
from app.screening.redact import redact
from app.screening.schema import Criterion as AICriterion
from app.storage import Storage, StorageError

log = logging.getLogger("hirelens.worker")


class NeedsAttention(Exception):
    """A person must look at this file (scan, unreadable, no criteria). Not retried."""


def _now() -> datetime:
    return datetime.now(UTC)


def _aware(dt: datetime | None) -> datetime | None:
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


def requeue_stuck(db: Session, *, minutes: int | None) -> int:
    """Put `running` rows back in the queue. minutes=None means all of them (startup)."""
    q = select(ProcessingQueue).where(ProcessingQueue.status == "running")
    n = 0
    cutoff = _now() - timedelta(minutes=minutes) if minutes is not None else None
    for row in db.scalars(q):
        locked = _aware(row.locked_at)
        if cutoff is None or locked is None or locked < cutoff:
            row.status = "queued"
            row.locked_at = None
            n += 1
    db.commit()
    return n


def claim_next(db: Session) -> ProcessingQueue | None:
    q = (
        select(ProcessingQueue)
        .where(
            ProcessingQueue.status.in_(("queued", "paused")),
            or_(ProcessingQueue.run_after.is_(None), ProcessingQueue.run_after <= _now()),
        )
        .order_by(ProcessingQueue.created_at)
        .limit(1)
    )
    if db.get_bind().dialect.name == "postgresql":
        q = q.with_for_update(skip_locked=True)
    row = db.scalar(q)
    if row is None:
        return None
    row.status = "running"
    row.locked_at = _now()
    row.attempts += 1
    row.run_after = None
    db.commit()
    return row


class _CountedProvider:
    """Counts every real AI call against the daily limit (the repair retry included)."""

    def __init__(self, inner: LLMProvider, db: Session, limit: int):
        self.inner, self.db, self.limit = inner, db, limit

    def complete_json(self, *, system: str, user: str) -> str:
        if not isinstance(self.inner, MockProvider):
            reserve_call(self.db, self.limit)
        return self.inner.complete_json(system=system, user=user)


def extract(data: bytes, ext: str, settings: Settings) -> ExtractedDocument:
    try:
        doc = extract_pdf(data) if ext == ".pdf" else extract_docx(data)
    except Exception as e:  # corrupt, encrypted, malformed: a person decides
        raise NeedsAttention("The file could not be read (corrupt or password-protected).") from e
    if len(doc.visible_text.strip()) < settings.min_resume_chars:
        if settings.allow_image_ocr:
            raise NeedsAttention(
                "Little or no text found (probably a scan), and OCR is enabled but not "
                "installed in this build."
            )
        raise NeedsAttention(
            "Little or no text found: this looks like a scan or image. Upload a text PDF/DOCX."
        )
    return doc


def _serialise_ratings(result) -> dict:
    return {
        cid: {
            "rating": r.rating,
            "must_have_status": r.must_have_status,
            "evidence": [{"quote": e.quote, "verified": e.verified} for e in r.evidence],
        }
        for cid, r in result.ratings.items()
    }


def _finish(db: Session, row: ProcessingQueue, resume: Resume, doc, result) -> None:
    contact = result.contact
    cand = Candidate(
        org_id=row.org_id,
        job_id=resume.job_id,
        stage="new",
        contact={
            "name": contact.name,
            "email": contact.emails[0] if contact.emails else None,
            "phone": contact.phones[0] if contact.phones else None,
            "urls": contact.urls,
        },
        tags=[],
    )
    db.add(cand)
    db.flush()
    db.add(
        Score(
            org_id=row.org_id,
            candidate_id=cand.id,
            ratings=_serialise_ratings(result),
            profile=result.profile.model_dump(),
            flags=[asdict(f) for f in result.flags],
            total=result.score.total,
            band=result.score.band,
            prompt_hash=result.prompt_hash,
        )
    )
    db.add(StageHistory(org_id=row.org_id, candidate_id=cand.id, to_stage="new"))
    resume.candidate_id = cand.id
    resume.text_redacted = redact(doc.visible_text, known_name=contact.name).text or None
    row.status = "done"
    row.last_error = None
    row.locked_at = None


def _retry_or_fail(row: ProcessingQueue, message: str, settings: Settings) -> None:
    row.last_error = message[:500]
    row.locked_at = None
    if row.attempts >= settings.queue_max_attempts:
        row.status = "failed"
    else:
        row.status = "queued"
        row.run_after = _now() + timedelta(seconds=30 * 2**row.attempts)


def _pause(row: ProcessingQueue, until: datetime, message: str) -> None:
    row.status = "paused"
    row.run_after = until
    row.locked_at = None
    row.attempts = max(0, row.attempts - 1)  # waiting for the limit is not the file's fault
    row.last_error = message


def process_next(
    session_factory: Callable[[], Session],
    storage: Storage,
    provider: LLMProvider | Callable[[], LLMProvider],
    settings: Settings,
) -> bool:
    """Claim and process one queued resume. Returns False when there is nothing to do."""
    with session_factory() as db:
        row = claim_next(db)
        if row is None:
            return False
        try:
            _process(db, row, storage, provider, settings)
        except NeedsAttention as e:
            db.rollback()
            row = db.get(ProcessingQueue, row.id)
            row.status, row.last_error, row.locked_at = "needs_attention", str(e), None
        except (DailyLimitHit, DailyLimitReached) as e:
            db.rollback()
            row = db.get(ProcessingQueue, row.id)
            until = e.resume_at if isinstance(e, DailyLimitHit) else next_reset()
            _pause(row, until, "Paused: the daily AI limit was reached.")
        except AIUnavailable as e:
            db.rollback()
            row = db.get(ProcessingQueue, row.id)
            _pause(row, _now() + timedelta(minutes=5), str(e))
        except (ScreeningError, StorageError) as e:
            db.rollback()
            row = db.get(ProcessingQueue, row.id)
            _retry_or_fail(row, str(e), settings)
        except ProviderError as e:
            db.rollback()
            row = db.get(ProcessingQueue, row.id)
            if e.transient:
                _retry_or_fail(row, str(e), settings)
            else:
                row.status, row.last_error, row.locked_at = "failed", str(e)[:500], None
        except Exception:  # never let one bad file stop the queue, and never leak details
            log.exception("unexpected error while processing queue row %s", row.id)
            db.rollback()
            row = db.get(ProcessingQueue, row.id)
            row.status, row.locked_at = "failed", None
            row.last_error = "Unexpected error while processing this file."
        db.commit()
        return True


def _process(db, row, storage, provider, settings) -> None:
    # Everything is read through org-scoped filters, using the queue row's own org_id.
    resume = db.scalar(
        select(Resume).where(Resume.org_id == row.org_id, Resume.id == row.resume_id)
    )
    if resume is None or not resume.storage_path:
        raise NeedsAttention("The uploaded file record is missing.")
    job = db.scalar(select(Job).where(Job.org_id == row.org_id, Job.id == resume.job_id))
    crits = list(
        db.scalars(
            select(Criterion)
            .where(Criterion.org_id == row.org_id, Criterion.job_id == resume.job_id)
            .order_by(Criterion.position, Criterion.name)
        )
    )
    if job is None or not crits:
        raise NeedsAttention("This job has no criteria yet. Add criteria, then retry.")
    ext = "." + resume.original_filename.rsplit(".", 1)[-1].lower()
    doc = extract(storage.get(resume.storage_path), ext, settings)
    ai_criteria = [
        AICriterion(
            id=str(c.id), name=c.name, type=c.type, must_have=c.must_have, weight=c.weight,
            description=c.description,
        )
        for c in crits
    ]  # fmt: skip
    llm = provider() if callable(provider) else provider
    result = screen_resume(
        doc.visible_text,
        ai_criteria,
        _CountedProvider(llm, db, settings.ai_daily_limit),
        hidden_text=doc.hidden_text,
        hidden_reasons=doc.hidden_reasons,
    )
    _finish(db, row, resume, doc, result)


class Worker:
    """One background thread draining the queue."""

    def __init__(self, session_factory, storage: Storage, settings: Settings, provider=None):
        self.session_factory = session_factory
        self.storage = storage
        self.settings = settings
        self.provider = provider or (lambda: get_provider(settings))
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        with self.session_factory() as db:
            n = requeue_stuck(db, minutes=None)
            if n:
                log.info("requeued %s interrupted resumes after restart", n)
        self._thread = threading.Thread(target=self._loop, name="hirelens-worker", daemon=True)
        self._thread.start()

    def wake(self) -> None:
        self._wake.set()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread:
            self._thread.join(timeout=10)

    def _loop(self) -> None:
        last_sweep = 0.0
        while not self._stop.is_set():
            try:
                now = _now().timestamp()
                if now - last_sweep > 60:
                    with self.session_factory() as db:
                        requeue_stuck(db, minutes=self.settings.queue_stuck_minutes)
                    last_sweep = now
                busy = process_next(
                    self.session_factory, self.storage, self.provider, self.settings
                )
            except Exception:
                log.exception("worker loop error")
                busy = False
            if not busy:
                self._wake.wait(timeout=5)
                self._wake.clear()
