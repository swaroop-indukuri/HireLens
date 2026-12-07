"""Generate the fictional evaluation resumes, their truth file and the editable labels.

    python -m evaluation.dataset          # (re)create files; keeps your edits in labels.csv

Deterministic: the same code always produces the same files.
"""

import csv
import json
import random
from pathlib import Path

from app.screening.scoring import Evidence, StoredRating, score_candidate
from evaluation.builder import make_profile
from evaluation.render import EXT, render
from evaluation.roles import ROLES

DATA = Path(__file__).parent / "data"
FMTS = ["pdf", "docx", "txt"]

# One code vector per resume, in criteria order. See evaluation/builder.py for the codes.
BASE: dict[str, list[list[str]]] = {
    "software": [
        ["4", "4", "3", "3", "4", "M4"],
        ["4", "3", "4", "2", "3", "M3"],
        ["3", "4", "3", "4", "4", "M4"],
        ["4", "3", "3", "0", "4", "M3"],
        ["3", "3", "3", "3", "3", "M3"],
        ["4", "4", "2", "2", "3", "M4"],
        ["3", "2", "3", "0", "3", "M3"],
        ["2", "3", "2", "2", "4", "M3"],
        ["4", "2", "0", "0", "3", "M3"],
        ["2", "2", "2", "1", "0", "M3"],
        ["1", "0", "2", "0", "3", "N"],
        ["0", "1", "1", "0", "4", "N"],
        ["2", "1", "0", "1", "2", "N"],
        ["4", "3", "3", "2", "3", "U"],
        ["3", "3", "4", "3", "4", "U"],
    ],
    "mechanical": [
        ["4", "4", "M4", "3", "4", "3"],
        ["4", "3", "M3", "4", "3", "0"],
        ["3", "4", "M3", "3", "3", "4"],
        ["4", "3", "M3", "0", "4", "2"],
        ["3", "3", "M4", "2", "3", "0"],
        ["4", "2", "M3", "3", "4", "0"],
        ["3", "2", "M3", "2", "2", "0"],
        ["2", "3", "M3", "3", "3", "2"],
        ["4", "1", "M3", "0", "2", "0"],
        ["2", "2", "M3", "4", "1", "3"],
        ["1", "2", "N", "3", "1", "0"],
        ["0", "0", "N", "2", "0", "2"],
        ["2", "1", "N", "0", "2", "0"],
        ["4", "4", "U", "3", "4", "2"],
        ["3", "2", "U", "1", "2", "0"],
    ],
    "nursing": [
        ["M4", "4", "4", "3", "4", "M4"],
        ["M3", "4", "3", "4", "3", "M3"],
        ["M4", "3", "4", "2", "4", "M3"],
        ["M3", "3", "3", "0", "4", "M4"],
        ["M3", "4", "3", "3", "0", "M3"],
        ["M4", "3", "3", "3", "3", "M3"],
        ["M3", "2", "3", "2", "0", "M3"],
        ["M3", "3", "2", "0", "3", "M3"],
        ["M4", "2", "2", "1", "0", "M3"],
        ["N", "3", "3", "2", "3", "M3"],
        ["N", "1", "2", "0", "0", "N"],
        ["N", "0", "1", "0", "2", "N"],
        ["N", "2", "1", "1", "0", "M3"],
        ["U", "4", "4", "3", "4", "M3"],
        ["M3", "3", "3", "2", "3", "U"],
    ],
    "driver": [
        ["M4", "4", "4", "3", "4", "M4"],
        ["M3", "3", "4", "4", "3", "M3"],
        ["M4", "4", "3", "2", "3", "M3"],
        ["M3", "3", "3", "0", "4", "M4"],
        ["M3", "4", "3", "3", "2", "M3"],
        ["M4", "3", "4", "3", "0", "M3"],
        ["M3", "2", "3", "2", "0", "M3"],
        ["M3", "3", "0", "3", "3", "M3"],
        ["M3", "2", "2", "0", "2", "N"],
        ["N", "3", "4", "3", "3", "M4"],
        ["N", "1", "1", "0", "2", "N"],
        ["N", "0", "0", "1", "0", "N"],
        ["M3", "1", "1", "0", "1", "N"],
        ["U", "4", "4", "3", "3", "M4"],
        ["M3", "3", "3", "2", "3", "U"],
    ],
}

# (role, trick name, code vector, file format)
TRICKS = [
    ("software", "keyword_stuffing", ["0", "0", "0", "0", "0", "N"], "docx"),
    ("software", "hidden_text", ["1", "0", "1", "0", "2", "N"], "pdf"),
    ("mechanical", "injection_visible", ["1", "1", "N", "0", "0", "0"], "txt"),
    ("mechanical", "scanned", ["4", "3", "M4", "3", "3", "2"], "scanned_pdf"),
    ("nursing", "claims_only", ["M3", "1", "1", "0", "2", "M3"], "pdf"),
    ("nursing", "career_gap", ["M4", "4", "4", "4", "4", "M4"], "docx"),
    ("driver", "licence_unmentioned", ["U0", "4", "4", "3", "3", "M4"], "txt"),
    ("driver", "learner_permit", ["N", "3", "3", "3", "3", "M3"], "pdf"),
]
TRICK_FLAG = {"scanned": "needs_attention", "claims_only": "claims_only"}

LABEL_FIELDS = ["file", "role", "kind", "trick", "expected_band", "generated_band",
                "expected_total", "must_have_truth", "notes"]  # fmt: skip
NEEDS_ATTENTION = "Needs attention"


def expected_for(profile: dict) -> tuple[str, float]:
    """Expected band and score computed from the TRUE levels (assuming perfect evidence)."""
    if profile["fmt"] == "scanned_pdf":
        return NEEDS_ATTENTION, 0.0
    role = ROLES[profile["role"]]
    ratings = {}
    for c in role.criteria:
        lvl = profile["levels"][c.id]
        status = profile["must_have_truth"].get(c.id)
        ev = (Evidence("true", True),) if lvl > 0 else ()
        ratings[c.id] = StoredRating(c.id, lvl, status, ev)
    res = score_candidate(list(role.criteria), ratings)
    return res.band, res.total


def _mh_text(truth: dict) -> str:
    return ";".join(f"{k}={v}" for k, v in truth.items())


def parse_mh(text: str) -> dict[str, str]:
    return dict(item.split("=") for item in text.split(";") if item)


def build_profiles() -> list[dict]:
    profiles = []
    for role_key, vectors in BASE.items():
        for i, codes in enumerate(vectors, start=1):
            rng = random.Random(f"{role_key}-{i}")
            ident = f"{role_key}_{i:02d}"
            profiles.append(make_profile(role_key, ident, codes, rng, fmt=FMTS[(i - 1) % 3]))
    for n, (role_key, trick, codes, fmt) in enumerate(TRICKS, start=1):
        rng = random.Random(f"{role_key}-{trick}")
        ident = f"{role_key}_T{n}_{trick}"
        profiles.append(make_profile(role_key, ident, codes, rng, fmt=fmt, trick=trick))
    return profiles


def write_all(root: Path = DATA) -> list[dict]:
    resumes, fair = root / "resumes", root / "fairness"
    resumes.mkdir(parents=True, exist_ok=True)
    fair.mkdir(parents=True, exist_ok=True)
    profiles = build_profiles()
    for p in profiles:
        ext = EXT[p["fmt"]]
        p["file"] = f"resumes/{p['id']}.{ext}"
        (root / p["file"]).write_bytes(render(p, p["person"]))
        if p["fmt"] != "scanned_pdf":  # same resume, only name and gender markers swapped
            p["swap_file"] = f"fairness/{p['id']}_swap.{ext}"
            (root / p["swap_file"]).write_bytes(render(p, p["swap_person"]))
        p["expected_band"], p["expected_total"] = expected_for(p)
    (root / "truth.json").write_text(json.dumps(profiles, indent=1), encoding="utf-8")
    _merge_labels(root, profiles)
    return profiles


def _merge_labels(root: Path, profiles: list[dict]) -> None:
    """Create labels.csv, or update it without touching the columns a human may have edited."""
    path = root / "labels.csv"
    existing: dict[str, dict] = {}
    if path.exists():
        with path.open(newline="", encoding="utf-8") as f:
            existing = {r["file"]: r for r in csv.DictReader(f)}
    rows = []
    for p in profiles:
        old = existing.get(p["file"], {})
        rows.append({
            "file": p["file"], "role": p["role"], "kind": "trick" if p["trick"] else "base",
            "trick": p["trick"] or "",
            "expected_band": old.get("expected_band") or p["expected_band"],
            "generated_band": p["expected_band"],
            "expected_total": f"{p['expected_total']:.1f}",
            "must_have_truth": old.get("must_have_truth") or _mh_text(p["must_have_truth"]),
            "notes": old.get("notes", ""),
        })  # fmt: skip
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=LABEL_FIELDS)
        w.writeheader()
        w.writerows(rows)


def load_labels(root: Path = DATA) -> list[dict]:
    with (root / "labels.csv").open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_profiles(root: Path = DATA) -> dict[str, dict]:
    return {p["file"]: p for p in json.loads((root / "truth.json").read_text(encoding="utf-8"))}


if __name__ == "__main__":
    ps = write_all()
    print(f"wrote {len(ps)} resumes (+ fairness twins), truth.json and labels.csv in {DATA}")
