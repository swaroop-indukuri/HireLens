"""LLM provider interface plus a free Mock provider for tests and local development.

Real providers (Gemini, Groq) arrive in a later step and implement the same protocol.
"""

import json
import re
from typing import Protocol


class LLMProvider(Protocol):
    def complete_json(self, *, system: str, user: str) -> str:
        """Return the model's raw text reply (expected to be one JSON object)."""
        ...


class ProviderError(Exception):
    """The AI call failed. `transient` errors are worth retrying with backoff."""

    def __init__(self, message: str, *, transient: bool = False):
        super().__init__(message)
        self.transient = transient


class RateLimitError(ProviderError):
    def __init__(self, message: str, *, retry_after: float | None = None, daily: bool = False):
        super().__init__(message, transient=not daily)
        self.retry_after = retry_after
        self.daily = daily


class DailyLimitReached(ProviderError):
    """No more AI calls today (or the limit stayed hit after every retry). Resume later."""


class MockProvider:
    """Deterministic stand-in. Costs nothing.

    - scripted: pass `responses`; each call returns the next item (the last one repeats).
      An Exception item is raised.
    - keyword (default): rates a criterion 3 if a word of its name appears in the resume and
      quotes that line, else 0.
    """

    def __init__(self, responses: list[str | Exception] | None = None):
        self.responses = responses
        self.calls: list[dict[str, str]] = []

    def complete_json(self, *, system: str, user: str) -> str:
        self.calls.append({"system": system, "user": user})
        if self.responses is not None:
            item = self.responses[min(len(self.calls) - 1, len(self.responses) - 1)]
            if isinstance(item, Exception):
                raise item
            return item
        if "<job_description>" in user:
            return self._draft_reply(user)
        if "<interview_context>" in user:
            return self._interview_reply(user)
        return self._keyword_reply(user)

    @staticmethod
    def _draft_reply(user: str) -> str:
        """Propose criteria from the bullet or requirement lines of a job description."""
        m = re.search(r"<job_description>\n(.*?)\n</job_description>", user, re.S)
        text = m.group(1) if m else ""
        lines = [re.sub(r"^[\s\-*•]+", "", ln).strip() for ln in text.splitlines()]
        lines = [ln for ln in lines if 8 <= len(ln) <= 200]
        out = []
        for ln in lines[:8]:
            low = ln.lower()
            must_words = r"\b(must|required|mandatory|licen[cs]e|registered|certified)\b"
            must = bool(re.search(must_words, low))
            if re.search(r"licen[cs]e|certif|registration|registered", low):
                kind = "licence"
            elif re.search(r"degree|diploma|qualification|b\.?sc|\biti\b", low):
                kind = "education"
            elif re.search(r"\d+\+?\s*years?|experience", low):
                kind = "experience"
            elif re.search(r"english|hindi|language|fluent", low):
                kind = "language"
            else:
                kind = "skill"
            out.append({
                "name": ln[:80], "type": kind, "must_have": must,
                "weight": 8 if must else 5, "description": ln,
            })  # fmt: skip
        return json.dumps({"criteria": out})

    @staticmethod
    def _interview_reply(user: str) -> str:
        m = re.search(r"<interview_context>\n(.*?)\n</interview_context>", user, re.S)
        rows = json.loads(m.group(1)) if m else []
        weak = [r for r in rows if r.get("rating", 0) < 3 or r.get("status") == "unclear"]
        qs = [
            {
                "topic": r["name"],
                "question": f"Tell me about a time you used {r['name']} at work.",
                "why": "The resume gave little or unclear evidence for this.",
            }
            for r in weak[:6]
        ]
        general = "What interests you about this role?"
        qs.append({"topic": "General", "question": general, "why": ""})
        return json.dumps({"questions": qs})

    @staticmethod
    def _keyword_reply(user: str) -> str:
        criteria = json.loads(re.search(r"<criteria>\n(.*?)\n</criteria>", user, re.S).group(1))
        resume = re.search(r"<resume>\n(.*?)\n</resume>", user, re.S).group(1)
        lines = [ln.strip() for ln in resume.splitlines() if ln.strip()]
        ratings, skills = [], []
        for c in criteria:
            words = [w.lower() for w in re.findall(r"[A-Za-z0-9+#]{3,}", c["name"])]
            hit = next((ln for ln in lines if any(w in ln.lower() for w in words)), None)
            entry: dict = {
                "criterion_id": c["id"],
                "rating": 3 if hit else 0,
                "evidence": [hit[:200]] if hit else [],
            }
            if c["must_have"]:
                entry["must_have_status"] = "met" if hit else "not_met"
            if hit and c["type"] == "skill":
                skills.append(c["name"])
            ratings.append(entry)
        profile = {
            "skills": skills,
            "experience": [],
            "education": [],
            "licences": [],
            "languages": [],
        }
        return json.dumps({"profile": profile, "ratings": ratings})
