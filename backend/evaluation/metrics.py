"""Metrics. Pure functions over labelled rows and screening outcomes (no AI, no I/O)."""

from collections import Counter

from evaluation.dataset import NEEDS_ATTENTION, parse_mh

SCALE = {"Strong": 0, "Possible": 1, "Not yet matched": 2}  # Review is off the scale
BANDS = ["Strong", "Possible", "Not yet matched", "Review"]


def spearman(xs: list[float], ys: list[float]) -> float | None:
    """Rank correlation with average ranks for ties. None if undefined."""
    n = len(xs)
    if n < 3:
        return None

    def ranks(v: list[float]) -> list[float]:
        order = sorted(range(n), key=lambda i: v[i])
        r = [0.0] * n
        i = 0
        while i < n:
            j = i
            while j + 1 < n and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                r[order[k]] = (i + j) / 2 + 1
            i = j + 1
        return r

    rx, ry = ranks(xs), ranks(ys)
    mx, my = sum(rx) / n, sum(ry) / n
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry, strict=True))
    den = (sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry)) ** 0.5
    return None if den == 0 else num / den


def precision_at_k(rows: list[dict], k: int, relevant: set[str]) -> tuple[float | None, int]:
    """rows: scored rows. Returns (precision, how many relevant exist in total)."""
    ranked = sorted(rows, key=lambda r: (-r["total"], r["file"]))[:k]
    total_rel = sum(1 for r in rows if r["expected_band"] in relevant)
    if not ranked:
        return None, total_rel
    return sum(1 for r in ranked if r["expected_band"] in relevant) / len(ranked), total_rel


def band_distance_ok(expected: str, actual: str) -> bool:
    if expected == actual:
        return True
    if expected in SCALE and actual in SCALE:
        return abs(SCALE[expected] - SCALE[actual]) <= 1
    return False


def join_rows(labels: list[dict], outcomes: dict[str, dict]) -> list[dict]:
    """One row per labelled resume that has an outcome."""
    rows = []
    for lab in labels:
        out = outcomes.get(lab["file"])
        if out is None:
            continue
        rows.append({
            "file": lab["file"], "role": lab["role"], "kind": lab["kind"], "trick": lab["trick"],
            "expected_band": lab["expected_band"], "generated_band": lab["generated_band"],
            "expected_total": float(lab["expected_total"]), "must_truth": parse_mh(lab["must_have_truth"]),
            "status": out["status"], "total": out.get("total"), "band": out.get("band"),
            "effective": out.get("effective", {}), "flags": out.get("flags", []),
            "reason": out.get("reason", ""),
        })  # fmt: skip
    return rows


def role_metrics(rows: list[dict]) -> dict:
    scored = [r for r in rows if r["status"] == "scored"]
    ranked = [r for r in scored if r["expected_band"] != NEEDS_ATTENTION]
    p5, n_strong = precision_at_k(ranked, 5, {"Strong"})
    p5_sp, n_sp = precision_at_k(ranked, 5, {"Strong", "Possible"})

    exact = sum(1 for r in ranked if r["band"] == r["expected_band"])
    near = sum(1 for r in ranked if band_distance_ok(r["expected_band"], r["band"]))
    confusion = Counter((r["expected_band"], r["band"]) for r in ranked)

    must = Counter()
    must_errors: list[dict] = []
    for r in ranked:
        for cid, truth in r["must_truth"].items():
            got = (r["effective"].get(cid) or {}).get("must_have_status") or "unclear"
            must["total"] += 1
            if got == truth:
                must["correct"] += 1
                continue
            if truth == "unclear":
                kind = "confident_on_unclear"
            elif got == "unclear":
                kind = "unclear_on_clear"
            else:
                kind = "wrong_way"
            must[kind] += 1
            must_errors.append({"file": r["file"], "criterion": cid, "truth": truth, "got": got,
                                "kind": kind})  # fmt: skip

    expected_na = [r for r in rows if r["expected_band"] == NEEDS_ATTENTION]
    return {
        "labelled": len(rows),
        "scored": len(ranked),
        "errors": [r["file"] for r in rows if r["status"] == "error"],
        "precision_at_5_strong": p5,
        "strong_available": n_strong,
        "precision_at_5_strong_or_possible": p5_sp,
        "strong_or_possible_available": n_sp,
        "band_exact": exact / len(ranked) if ranked else None,
        "band_within_one": near / len(ranked) if ranked else None,
        "spearman": spearman([r["expected_total"] for r in ranked], [r["total"] for r in ranked]),
        "confusion": {f"{e}|{a}": n for (e, a), n in sorted(confusion.items())},
        "must_have": dict(must),
        "must_have_accuracy": must["correct"] / must["total"] if must["total"] else None,
        "must_have_errors": must_errors,
        "needs_attention_expected": len(expected_na),
        "needs_attention_correct": sum(1 for r in expected_na if r["status"] == "needs_attention"),
        "label_edits": sum(1 for r in rows if r["expected_band"] != r["generated_band"]),
    }


def biggest_misses(rows: list[dict], n: int = 5) -> list[dict]:
    """Resumes whose score is furthest from the expected score (the weak spots to read)."""
    scored = [r for r in rows if r["status"] == "scored" and r["expected_band"] != NEEDS_ATTENTION]
    scored.sort(key=lambda r: -abs(r["total"] - r["expected_total"]))
    return [
        {"file": r["file"], "expected_total": r["expected_total"], "total": r["total"],
         "expected_band": r["expected_band"], "band": r["band"]}
        for r in scored[:n]
    ]  # fmt: skip
