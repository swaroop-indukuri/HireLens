"""Strict data models for the screening engine.

Everything the AI returns is validated against these models. The AI never supplies a
total score: that is computed in code (see scoring.py).
"""

import json
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

CriterionType = Literal["skill", "experience", "education", "licence", "language", "other"]
MustHaveStatus = Literal["met", "not_met", "unclear"]

RATING_LABELS = {
    0: "none",
    1: "weak",
    2: "partial",
    3: "good",
    4: "strong / fully proven",
}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Criterion(Strict):
    id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    type: CriterionType = "other"
    must_have: bool = False
    weight: int = Field(ge=1, le=10)
    description: str = Field(default="", max_length=1000)  # what counts as proof


class ExperienceItem(Strict):
    role: str = Field(max_length=200)
    organisation: str | None = Field(default=None, max_length=200)
    years: float | None = Field(default=None, ge=0, le=70)
    summary: str = Field(default="", max_length=500)


class EducationItem(Strict):
    qualification: str = Field(max_length=200)
    institution: str | None = Field(default=None, max_length=200)
    year: int | None = Field(default=None, ge=1950, le=2100)


class Profile(Strict):
    skills: list[str] = Field(default_factory=list, max_length=60)
    experience: list[ExperienceItem] = Field(default_factory=list, max_length=30)
    education: list[EducationItem] = Field(default_factory=list, max_length=20)
    licences: list[str] = Field(default_factory=list, max_length=20)
    languages: list[str] = Field(default_factory=list, max_length=20)


MAX_QUOTES = 3
MAX_QUOTE_CHARS = 400


class CriterionRating(Strict):
    criterion_id: str
    rating: int = Field(ge=0, le=4)
    must_have_status: MustHaveStatus | None = None
    evidence: list[str] = Field(default_factory=list, max_length=MAX_QUOTES)

    @field_validator("rating", mode="before")
    @classmethod
    def _integral_rating(cls, v: Any) -> Any:
        if isinstance(v, bool):
            raise ValueError("rating must be an integer 0-4, not a boolean")
        if isinstance(v, float):
            if not v.is_integer():
                raise ValueError("rating must be a whole number 0-4")
            return int(v)
        return v

    @field_validator("evidence")
    @classmethod
    def _clean_quotes(cls, quotes: list[str]) -> list[str]:
        cleaned = [q.strip() for q in quotes if q and q.strip()]
        if any(len(q) > MAX_QUOTE_CHARS for q in cleaned):
            raise ValueError(f"each evidence quote must be at most {MAX_QUOTE_CHARS} characters")
        return cleaned


class AIOutput(Strict):
    profile: Profile
    ratings: list[CriterionRating]


class BadAIOutput(Exception):
    """The AI reply was not valid JSON, or did not match the schema or the criteria."""


_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


def _extract_json_text(raw: str) -> str:
    s = _FENCE.sub("", raw.strip())
    start, end = s.find("{"), s.rfind("}")
    if start == -1 or end <= start:
        raise BadAIOutput("reply contains no JSON object")
    return s[start : end + 1]


def validate_against_criteria(output: AIOutput, criteria: list[Criterion]) -> AIOutput:
    """Exactly one rating per criterion; must-haves need a status."""
    expected = {c.id: c for c in criteria}
    seen: set[str] = set()
    for r in output.ratings:
        if r.criterion_id not in expected:
            raise BadAIOutput(f"unknown criterion_id {r.criterion_id!r}")
        if r.criterion_id in seen:
            raise BadAIOutput(f"duplicate rating for {r.criterion_id!r}")
        seen.add(r.criterion_id)
        crit = expected[r.criterion_id]
        if crit.must_have and r.must_have_status is None:
            raise BadAIOutput(f"must-have criterion {r.criterion_id!r} needs must_have_status")
        if not crit.must_have:
            r.must_have_status = None
    missing = set(expected) - seen
    if missing:
        raise BadAIOutput(f"missing ratings for {sorted(missing)}")
    return output


def parse_ai_output(raw: str, criteria: list[Criterion]) -> AIOutput:
    """Parse and validate the model's reply. Raises BadAIOutput with a readable reason."""
    try:
        data = json.loads(_extract_json_text(raw))
    except json.JSONDecodeError as e:
        raise BadAIOutput(f"invalid JSON: {e}") from e
    try:
        output = AIOutput.model_validate(data)
    except ValidationError as e:
        problems = "; ".join(
            f"{'.'.join(map(str, err['loc']))}: {err['msg']}" for err in e.errors()[:5]
        )
        raise BadAIOutput(f"schema errors: {problems}") from e
    return validate_against_criteria(output, criteria)
