"""Remove personal and protected details before any AI call.

Best effort: pattern-based redaction of free text cannot be perfect. Contact details are
returned separately so the recruiter can still see them; they are never sent to the AI.
Name, photo, gender, age, religion, caste, marital status, address, phone and email are
never used for scoring.
"""

import re
from collections import Counter
from dataclasses import dataclass, field


@dataclass
class Contact:
    name: str | None = None
    emails: list[str] = field(default_factory=list)
    phones: list[str] = field(default_factory=list)
    urls: list[str] = field(default_factory=list)


@dataclass
class RedactionResult:
    text: str
    contact: Contact
    removed: Counter = field(default_factory=Counter)


EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
URL = re.compile(
    r"(?:https?://|www\.)\S+"
    r"|\b(?:linkedin|github|gitlab|twitter|x|facebook|instagram|t)\.(?:com|me)/\S+",
    re.I,
)
HANDLE = re.compile(r"(?<![\w@])@[A-Za-z0-9_.]{3,}")
PHONE = re.compile(r"(?<![\w.])\+?\(?\d[\d\s().\-]{7,18}\d(?!\w)")
MONTH_YEAR = re.compile(r"\b(?:0?[1-9]|1[0-2])[./-](?:19|20)\d{2}\b")

# Whole line is removed when it starts with one of these labels.
PERSONAL_LABEL = re.compile(
    r"^\s*(?:date\s+of\s+birth|d\.?o\.?b\.?|birth\s*date|born|age|gender|sex|"
    r"marital\s+status|religion|caste|sub[- ]?caste|community|"
    r"father'?s?(?:\s+name)?|mother'?s?(?:\s+name)?|spouse(?:'s)?(?:\s+name)?|"
    r"husband(?:'s)?(?:\s+name)?|wife(?:'s)?(?:\s+name)?|"
    r"category\s*(?=[:\-–]\s*(?:general|obc|sc|st|ews|bc)\b)|"
    r"photo(?:graph)?|passport[- ]size\s+photo(?:graph)?)\s*[:\-–(].*$",
    re.I,
)
NAME_LABEL = re.compile(r"^\s*(?:full\s+)?name\s*[:\-–]\s*(?P<name>.+)$", re.I)
ADDRESS_LABEL = re.compile(
    r"^\s*(?:permanent\s+|current\s+|present\s+|residential\s+|home\s+|mailing\s+)?"
    r"(?:address|residence)\s*[:\-–].*$",
    re.I,
)
# Inline (mid-line) personal facts.
INLINE = [
    re.compile(r"\b(?:gender|sex)\s*[:\-–]\s*\w+", re.I),
    re.compile(r"\bmarital\s+status\s*[:\-–]\s*\w+", re.I),
    re.compile(r"\b(?:unmarried|married|divorced|widowed|widower)\b", re.I),
    re.compile(r"\b(?:age|aged)\s*[:\-]?\s*\d{2}\b", re.I),
    re.compile(r"\b\d{2}\s*(?:years?|yrs?)[\s-]*old\b", re.I),
    re.compile(r"\b(?:date\s+of\s+birth|d\.o\.b\.?|dob)\s*[:\-–]?\s*[\w/ .,\-]{6,20}", re.I),
    re.compile(r"\b(?:mr|mrs|ms|miss|mx)\.\s+(?=[A-Z])"),
]
POSTAL = [
    re.compile(
        r"\b(?:pin(?:\s*code)?|zip(?:\s*code)?|postal\s*code)\s*[:\-]?\s*\d{4,6}(?:-\d{4})?\b",
        re.I,
    ),
    re.compile(r"\b[A-Z]{2}\s+\d{5}(?:-\d{4})?\b"),  # US "TX 78701"
    re.compile(
        r"\b\d{1,5}[A-Za-z]?\s+(?:[A-Z][\w.']*\s+){1,3}"
        r"(?:Street|St|Road|Rd|Avenue|Ave|Lane|Ln|Drive|Dr|Boulevard|Blvd|Nagar|Colony|Layout)\b\.?"
    ),
]

SECTION_HEADER = re.compile(r"^[A-Z][A-Z &/]{3,40}$")
LABEL_LINE = re.compile(r"^\s*[\w ]{1,30}:")

HEADING_WORDS = {
    "resume", "curriculum", "vitae", "cv", "profile", "summary", "objective", "contact",
    "personal", "details", "experience", "education", "skills", "page", "about", "me",
}  # fmt: skip
ROLE_WORDS = {
    "engineer", "developer", "nurse", "technician", "driver", "manager", "executive",
    "accountant", "analyst", "officer", "assistant", "specialist", "consultant", "sales",
    "senior", "junior", "staff", "mechanical", "software", "electrician", "fitter",
    "operator", "supervisor", "clerk", "administrator", "associate", "lead", "intern",
    "delivery", "registered", "certified", "technical", "support", "designer", "tester",
    "hospital", "clinic", "ltd", "limited", "inc", "llc", "pvt", "company", "corporation",
    "university", "college", "school", "institute", "motors", "services", "group", "general",
    "centre", "center", "city", "industries", "technologies", "systems", "solutions", "bank",
    "department", "healthcare", "logistics", "transport", "express", "foods", "works",
}  # fmt: skip
NAME_TOKEN = re.compile(r"[A-Za-z][A-Za-z.'\-]*")


def guess_name(text: str) -> str | None:
    """Heuristic: a short, capitalised first line that is not a heading or a job title."""
    seen = 0
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        seen += 1
        if seen > 3:
            break
        tokens = line.split()
        if not 2 <= len(tokens) <= 4:
            continue
        if not all(NAME_TOKEN.fullmatch(t) and t[0].isupper() for t in tokens):
            continue
        lowered = {t.lower().strip(".") for t in tokens}
        if lowered & HEADING_WORDS or lowered & ROLE_WORDS:
            continue
        return line
    return None


PRONOUN = re.compile(r"\b(he|she|him|himself|herself|hers|his|her)\b(?=(\W+(\w+))?)", re.I)
_THEY = {"he": "they", "she": "they", "him": "them", "himself": "themselves",
         "herself": "themselves", "hers": "theirs", "his": "their"}  # fmt: skip
# After "her", these words mean it is the object pronoun ("assisted her in..."), not the
# possessive ("her team").
_NOT_NOUN = {"to", "in", "on", "at", "for", "with", "and", "as", "by", "from", "that", "but",
             "or", "because", "after", "before", "when", "while", "if", "so", "than", "into",
             "during", "about", "through", "over", "under", "of"}  # fmt: skip


def neutralise_pronouns(text: str) -> tuple[str, int]:
    """he/she/his/her/him -> they/their/them, so gender cannot reach the AI through pronouns."""
    count = 0

    def repl(m: re.Match) -> str:
        nonlocal count
        word = m.group(1)
        low = word.lower()
        if low == "her":
            nxt = (m.group(3) or "").lower()
            new = "them" if (not nxt or nxt in _NOT_NOUN) else "their"
        else:
            new = _THEY[low]
        count += 1
        if word.isupper() and len(word) > 1:
            return new.upper()
        return new.capitalize() if word[0].isupper() else new

    return PRONOUN.sub(repl, text), count


def _phone_ok(m: str) -> bool:
    digits = re.sub(r"\D", "", m)
    if not (10 <= len(digits) <= 15 or (m.lstrip().startswith("+") and 8 <= len(digits) <= 15)):
        return False
    tokens = re.findall(r"\d+", m)
    if all(len(t) == 4 and 1950 <= int(t) <= 2100 for t in tokens):
        return False  # a run of years, not a phone number
    return not MONTH_YEAR.search(m)


def redact(text: str, known_name: str | None = None) -> RedactionResult:
    removed: Counter = Counter()
    contact = Contact()

    def collect(pattern: re.Pattern, s: str, label: str, bucket: list[str] | None) -> str:
        def repl(m: re.Match) -> str:
            removed[label.strip("[]").lower()] += 1
            if bucket is not None:
                bucket.append(m.group(0))
            return label

        return pattern.sub(repl, s)

    t = text
    t = collect(EMAIL, t, "[EMAIL]", contact.emails)
    t = collect(URL, t, "[URL]", contact.urls)
    t = collect(HANDLE, t, "[HANDLE]", None)

    def phone_repl(m: re.Match) -> str:
        if not _phone_ok(m.group(0)):
            return m.group(0)
        removed["phone"] += 1
        contact.phones.append(m.group(0).strip())
        return "[PHONE]"

    t = PHONE.sub(phone_repl, t)

    name = known_name or guess_name(t)

    lines = t.split("\n")
    out: list[str] = []
    i = 0
    while i < len(lines):
        ln = lines[i]
        nm = NAME_LABEL.match(ln)
        if nm:
            name = name or nm.group("name").strip()
            removed["name"] += 1
            out.append("[NAME]")
        elif ADDRESS_LABEL.match(ln):
            removed["address"] += 1
            out.append("[ADDRESS]")
            for _ in range(2):  # a wrapped address continues on the next short lines
                nxt = lines[i + 1] if i + 1 < len(lines) else ""
                if (
                    nxt.strip()
                    and len(nxt) < 80
                    and re.search(r"[,\d]", nxt)
                    and ":" not in nxt
                    and not SECTION_HEADER.match(nxt.strip())
                ):
                    i += 1
                else:
                    break
        elif PERSONAL_LABEL.match(ln):
            removed["personal"] += 1
            out.append("[PERSONAL]")
        else:
            out.append(ln)
        i += 1
    t = "\n".join(out)

    for pat in INLINE:
        t = collect(pat, t, "[PERSONAL]", None)
    for pat in POSTAL:
        t = collect(pat, t, "[ADDRESS]", None)

    if name:
        contact.name = name
        body = r"\s+".join(map(re.escape, name.split()))
        pattern = re.compile(rf"(?<!\w){body}(?!\w)", re.I)
        t = collect(pattern, t, "[NAME]", None)

    t, n_pronouns = neutralise_pronouns(t)
    if n_pronouns:
        removed["pronoun"] = n_pronouns
    return RedactionResult(text=t, contact=contact, removed=removed)
