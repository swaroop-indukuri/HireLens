"""One AI call per resume: redact, ask, validate, verify quotes, score in code."""

from dataclasses import dataclass, field

from app.screening.flags import Flag, find_prompt_injection, hidden_text_flags
from app.screening.prompt import SYSTEM_PROMPT, build_user_prompt, prompt_hash
from app.screening.provider import LLMProvider
from app.screening.quotes import QuoteVerifier
from app.screening.redact import Contact, redact
from app.screening.schema import AIOutput, BadAIOutput, Criterion, Profile, parse_ai_output
from app.screening.scoring import (
    Evidence,
    ScoreResult,
    StoredRating,
    Thresholds,
    score_candidate,
)


class ScreeningError(Exception):
    """The AI output stayed invalid after the allowed repair attempts."""


@dataclass
class ScreeningResult:
    profile: Profile
    ratings: dict[str, StoredRating]  # store these; rescore() needs nothing else
    score: ScoreResult
    contact: Contact  # for the recruiter only; never sent to the AI
    flags: list[Flag] = field(default_factory=list)
    prompt_hash: str = ""
    ai_calls: int = 0


def build_stored_ratings(output: AIOutput, resume_text: str) -> dict[str, StoredRating]:
    verifier = QuoteVerifier(resume_text)
    return {
        r.criterion_id: StoredRating(
            criterion_id=r.criterion_id,
            rating=r.rating,
            must_have_status=r.must_have_status,
            evidence=tuple(Evidence(q, verifier.verify(q)) for q in r.evidence),
        )
        for r in output.ratings
    }


def rescore(
    criteria: list[Criterion],
    ratings: dict[str, StoredRating],
    thresholds: Thresholds = Thresholds(),
) -> ScoreResult:
    """Recalculate after weights change. Uses stored ratings only: no provider, no AI call."""
    return score_candidate(criteria, ratings, thresholds)


def screen_resume(
    text: str,
    criteria: list[Criterion],
    provider: LLMProvider,
    *,
    hidden_text: str = "",
    hidden_reasons: list[str] | None = None,
    known_name: str | None = None,
    thresholds: Thresholds = Thresholds(),
    max_repair_attempts: int = 1,
) -> ScreeningResult:
    """`text` is the visible resume text; `hidden_text` is whatever hidden.py set aside.

    The AI is called once. Only if its reply is invalid is a repair call made (at most
    `max_repair_attempts`), so the normal cost is exactly one call per resume.
    """
    redaction = redact(text, known_name=known_name)
    redacted = redaction.text

    flags = find_prompt_injection(redacted)
    flags += hidden_text_flags(hidden_text, hidden_reasons or [])
    flags += find_prompt_injection(hidden_text, source="hidden text")

    user = build_user_prompt(redacted, criteria)
    digest = prompt_hash(SYSTEM_PROMPT, user)

    calls = 0
    prompt = user
    last_error = ""
    output: AIOutput | None = None
    for _ in range(1 + max_repair_attempts):
        calls += 1
        raw = provider.complete_json(system=SYSTEM_PROMPT, user=prompt)
        try:
            output = parse_ai_output(raw, criteria)
            break
        except BadAIOutput as e:
            last_error = str(e)
            prompt = (
                f"{user}\n\nYour previous reply was invalid ({last_error}). "
                "Reply again with ONLY the JSON object described in the instructions."
            )
    if output is None:
        raise ScreeningError(f"AI output invalid after {calls} call(s): {last_error}")

    ratings = build_stored_ratings(output, redacted)
    score = score_candidate(criteria, ratings, thresholds)
    return ScreeningResult(
        profile=output.profile,
        ratings=ratings,
        score=score,
        contact=redaction.contact,
        flags=flags,
        prompt_hash=digest,
        ai_calls=calls,
    )
