"""Warn when a criterion asks for a protected attribute (age, gender, religion, ...).

HireLens never scores on these. This is a safety net for the *criteria a person writes or an AI
proposes*: it only warns, and the person can still acknowledge and save (some roles have real,
lawful requirements), but the warning is recorded in the audit log.
"""

import re
from dataclasses import asdict, dataclass

# (attribute, pattern). `age` avoids "age-appropriate" and "average"; `single` is left out
# on purpose ("single-handedly") in favour of explicit marital words.
_RULES: list[tuple[str, re.Pattern[str]]] = [
    (
        "age",
        re.compile(
            r"\b(age(?!-)|aged|years? old|youth(ful)?|older than|date of birth|dob|"
            r"birth ?date|freshers? only|recent graduates? only|"
            r"young(er)?\s+(candidate|applicant|person|professional|graduate)s?|"
            r"under \d{2}|below \d{2}|above \d{2}|over \d{2} years)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "gender",
        re.compile(
            r"\b(gender|sex|male|female|man|men|woman|women|boys?|girls?|lady|ladies|"
            r"gentlem[ae]n|husband|wife|he/she)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "religion",
        re.compile(
            r"\b(religio\w*|hindu|muslim|christian|sikh|buddhist|jain|jewish)\b", re.IGNORECASE
        ),
    ),
    ("caste", re.compile(r"\b(caste|brahmin|dalit|obc|scheduled (caste|tribe))\b", re.I)),
    (
        "marital or family status",
        re.compile(
            r"\b(marital|married|unmarried|single status|bachelor status|pregnan\w*|"
            r"have children|number of children|family status|parenthood|maternity)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "nationality or ethnicity",
        re.compile(
            r"\b(nationality|citizen(ship)? of|ethnic\w*|race|racial|native[- ]born|"
            r"skin colou?r)\b",
            re.IGNORECASE,
        ),
    ),
    ("appearance", re.compile(r"\b(photo(graph)?s?|good[- ]looking|attractive)\b", re.I)),
    ("disability or health", re.compile(r"\b(disabilit\w*|disabled|handicap\w*)\b", re.I)),
]

_ADVICE = (
    "Describe the skill or requirement the job really needs instead. HireLens does not use "
    "this attribute for scoring."
)


@dataclass(frozen=True)
class Warning_:
    index: int
    attribute: str
    matched: str
    message: str


def check_text(text: str) -> list[tuple[str, str]]:
    found = []
    for attribute, pattern in _RULES:
        m = pattern.search(text)
        if m:
            found.append((attribute, m.group(0)))
    return found


def check_criteria(items: list[tuple[str, str]]) -> list[dict]:
    """items: (name, description) per criterion. Returns warnings with the criterion index."""
    out = []
    for i, (name, description) in enumerate(items):
        for attribute, matched in check_text(f"{name}\n{description}"):
            out.append(
                asdict(
                    Warning_(
                        index=i,
                        attribute=attribute,
                        matched=matched,
                        message=f'"{matched}" looks like a reference to {attribute}. {_ADVICE}',
                    )
                )
            )
    return out
