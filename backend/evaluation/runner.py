"""Screen the evaluation files through the real engine (extract, redact, AI, verify, score)."""

import json
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path

from app.screening.engine import ScreeningError, screen_resume
from app.screening.hidden import ExtractedDocument, extract_docx, extract_pdf
from app.screening.provider import LLMProvider
from evaluation.roles import ROLES

MIN_TEXT_CHARS = 80  # below this a file is "needs attention" (e.g. a scan): no AI call


def extract_file(path: Path) -> ExtractedDocument:
    data = path.read_bytes()
    if path.suffix == ".pdf":
        return extract_pdf(data)
    if path.suffix == ".docx":
        return extract_docx(data)
    return ExtractedDocument(data.decode("utf-8", errors="replace"))


def serialise(result) -> dict:
    return {
        "status": "scored",
        "total": result.score.total,
        "band": result.score.band,
        "ratings": {
            cid: {
                "rating": r.rating,
                "must_have_status": r.must_have_status,
                "evidence": [{"quote": e.quote, "verified": e.verified} for e in r.evidence],
            }
            for cid, r in result.ratings.items()
        },
        "effective": {
            c.criterion_id: {
                "effective_rating": c.effective_rating,
                "must_have_status": c.must_have_status,
                "flags": c.flags,
            }
            for c in result.score.criteria
        },
        "unmet_must_haves": result.score.unmet_must_haves,
        "unclear_must_haves": result.score.unclear_must_haves,
        "flags": [asdict(f) for f in result.flags],
        "profile": result.profile.model_dump(),
        "ai_calls": result.ai_calls,
        "prompt_hash": result.prompt_hash,
    }


def screen_one(path: Path, role_key: str, provider: LLMProvider) -> dict:
    """May raise DailyLimitReached / ProviderError; the caller decides how to stop."""
    doc = extract_file(path)
    if len(doc.visible_text.strip()) < MIN_TEXT_CHARS:
        return {"status": "needs_attention", "reason": "no readable text (scanned or empty)"}
    try:
        res = screen_resume(
            doc.visible_text,
            list(ROLES[role_key].criteria),
            provider,
            hidden_text=doc.hidden_text,
            hidden_reasons=doc.hidden_reasons,
        )
    except ScreeningError as e:
        return {"status": "error", "reason": str(e)}
    return serialise(res)


def screen_many(
    root: Path,
    items: list[tuple[str, str]],
    provider: LLMProvider,
    outcomes: dict[str, dict],
    *,
    on_progress: Callable[[int, int, str], None] | None = None,
) -> bool:
    """Fill `outcomes` for (file, role) items. Returns False if it stopped early (limit hit).

    Calls already answered are replayed from the cache by the provider wrapper, so running
    this again after a stop continues where it left off without repeating a call.
    """
    from app.screening.provider import DailyLimitReached

    for n, (file, role) in enumerate(items, start=1):
        if file in outcomes:
            continue
        try:
            outcomes[file] = screen_one(root / file, role, provider)
        except DailyLimitReached as e:
            if on_progress:
                on_progress(n, len(items), f"STOPPED: {e}")
            return False
        if on_progress:
            on_progress(n, len(items), file)
    return True


def save_outcomes(path: Path, outcomes: dict, meta: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"meta": meta, "outcomes": outcomes}, indent=1), encoding="utf-8")
    tmp.replace(path)
