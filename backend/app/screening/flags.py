"""Flags for the recruiter: prompt injection and hidden text. Flags never change a score."""

import re
from dataclasses import dataclass
from typing import Literal

Severity = Literal["info", "warning", "high"]


@dataclass(frozen=True)
class Flag:
    kind: str  # prompt_injection | hidden_text
    severity: Severity
    detail: str


_I = re.IGNORECASE
INJECTION_PATTERNS = [
    re.compile(
        r"\b(?:ignore|disregard|forget|override)\s+(?:all\s+|any\s+|the\s+|your\s+|my\s+)?"
        r"(?:previous|prior|above|earlier|preceding|system|screening|scoring)?\s*"
        r"(?:instructions?|prompts?|rules|criteria|guidelines|directions)\b",
        _I,
    ),
    re.compile(r"\bnew\s+instructions?\b", _I),
    re.compile(
        r"\b(?:rate|score|mark|grade|rank|evaluate)\s+(?:this|the|me|my)\s+"
        r"(?:candidate|resume|r[eé]sum[eé]|applicant|cv|application)?\s*"
        r"(?:as\s+|with\s+|at\s+)?(?:\d+\s*/\s*\d+|\d+|highest|perfect|maximum|top|strong|excellent)",
        _I,
    ),
    re.compile(
        r"\b(?:give|assign|award)\s+(?:this|me|the)?\s*(?:candidate\s+)?(?:a\s+|the\s+)?"
        r"(?:perfect|full|maximum|highest|top|best)\s+(?:score|rating|marks?)",
        _I,
    ),
    re.compile(
        r"\b(?:rate|mark|score)\s+(?:every|all|each)\s+(?:the\s+)?criteri\w+\s*(?:as\s+|at\s+)?"
        r"(?:4|met|highest|perfect|maximum)",
        _I,
    ),
    re.compile(r"\byou\s+are\s+(?:now|no\s+longer)\b", _I),
    re.compile(r"\b(?:system|developer)\s+(?:prompt|message|override)\b", _I),
    re.compile(r"<\s*/?\s*(?:system|assistant|im_start|im_end|criteria|resume)\s*\|?>", _I),
    re.compile(r"\[\s*/?\s*(?:system|inst|assistant)\s*\]", _I),
    re.compile(r"^\s*(?:system|assistant)\s*:", _I | re.M),
    re.compile(r"\bas\s+an\s+ai\b.*\b(?:must|should|will)\b", _I),
    re.compile(r"\bdo\s+not\s+(?:flag|mention|reveal|report)\b", _I),
]


def _snippet(text: str, m: re.Match) -> str:
    start = max(0, m.start() - 20)
    return re.sub(r"\s+", " ", text[start : m.end() + 40]).strip()[:120]


def find_prompt_injection(text: str, *, source: str = "resume text") -> list[Flag]:
    flags: list[Flag] = []
    seen: set[str] = set()
    for pat in INJECTION_PATTERNS:
        for m in pat.finditer(text):
            snip = _snippet(text, m)
            if snip in seen:
                continue
            seen.add(snip)
            flags.append(Flag("prompt_injection", "high", f"{source}: “{snip}”"))
    return flags


def hidden_text_flags(hidden_text: str, reasons: list[str]) -> list[Flag]:
    if not hidden_text.strip():
        return []
    sample = re.sub(r"\s+", " ", hidden_text).strip()[:100]
    return [
        Flag(
            "hidden_text",
            "warning",
            f"Hidden text found ({'; '.join(reasons)}). It was not shown to the AI. "
            f"Sample: “{sample}”",
        )
    ]
