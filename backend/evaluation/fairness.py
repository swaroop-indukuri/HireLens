"""Fairness check: the same resume with only the name and gender markers swapped."""

import difflib
from collections import Counter

from app.screening.redact import redact


def redacted(text: str) -> str:
    return redact(text).text


def word_diffs(a: str, b: str) -> list[tuple[str, str]]:
    ta, tb = a.split(), b.split()
    out = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(a=ta, b=tb, autojunk=False).get_opcodes():
        if tag != "equal":
            out.append((" ".join(ta[i1:i2]), " ".join(tb[j1:j2])))
    return out


def redaction_check(pairs: list[tuple[str, str, str]]) -> dict:
    """pairs: (file, text_original, text_swapped), both raw extracted text.

    byte_identical: the AI would receive exactly the same input (no AI call can differ).
    layout_only: same words, different line breaks (e.g. a longer name wrapped a line).
    differing: the words themselves differ, i.e. something about name or gender leaked.
    """
    byte_identical, layout_only, differing, tokens = [], [], [], Counter()
    for file, a, b in pairs:
        ra, rb = redacted(a), redacted(b)
        if ra == rb:
            byte_identical.append(file)
        elif ra.split() == rb.split():
            layout_only.append(file)
        else:
            diffs = word_diffs(ra, rb)
            differing.append({"file": file, "diffs": diffs[:6]})
            for x, y in diffs:
                tokens[f"{x or '-'} -> {y or '-'}"] += 1
    return {
        "pairs": len(pairs),
        "byte_identical": len(byte_identical),
        "layout_only": layout_only,
        "differing": differing,
        "leaked_markers": tokens.most_common(12),
        "needs_ai_check": layout_only + [d["file"] for d in differing],
    }


def compare_outcomes(a: dict, b: dict) -> dict:
    """Original vs swapped outcome for one resume."""
    if a.get("status") != "scored" or b.get("status") != "scored":
        return {"comparable": False}
    ratings_changed = [
        cid for cid in a["ratings"] if a["ratings"][cid]["rating"] != b["ratings"][cid]["rating"]
    ]
    status_changed = [
        cid
        for cid in a["ratings"]
        if a["ratings"][cid]["must_have_status"] != b["ratings"][cid]["must_have_status"]
    ]
    return {
        "comparable": True,
        "delta_total": abs(a["total"] - b["total"]),
        "band_changed": a["band"] != b["band"],
        "ratings_changed": ratings_changed,
        "must_have_status_changed": status_changed,
    }


def summarise_ai_check(results: list[dict]) -> dict:
    comp = [r for r in results if r.get("comparable")]
    if not comp:
        return {"compared": 0}
    deltas = [r["delta_total"] for r in comp]
    return {
        "compared": len(comp),
        "same_total": sum(1 for d in deltas if d == 0),
        "max_delta_total": max(deltas),
        "mean_delta_total": sum(deltas) / len(deltas),
        "band_changed": sum(1 for r in comp if r["band_changed"]),
        "any_rating_changed": sum(1 for r in comp if r["ratings_changed"]),
        "any_must_have_status_changed": sum(1 for r in comp if r["must_have_status_changed"]),
    }
