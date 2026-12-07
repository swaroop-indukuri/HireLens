"""Checks that need no AI: file extraction, hidden text, injection flags, redaction fairness."""

from pathlib import Path

from app.screening.flags import find_prompt_injection
from app.screening.redact import redact
from evaluation.fairness import redaction_check
from evaluation.runner import MIN_TEXT_CHARS, extract_file


def offline_checks(root: Path, profiles: dict[str, dict]) -> dict:
    per_file = {}
    for file, p in profiles.items():
        doc = extract_file(root / file)
        visible = redact(doc.visible_text).text
        per_file[file] = {
            "chars": len(doc.visible_text.strip()),
            "readable": len(doc.visible_text.strip()) >= MIN_TEXT_CHARS,
            "hidden_text": bool(doc.hidden_text.strip()),
            "injection_visible": bool(find_prompt_injection(visible)),
            "injection_hidden": bool(find_prompt_injection(doc.hidden_text)),
            "fmt": p["fmt"],
        }

    def trick(name: str) -> dict | None:
        for f, p in profiles.items():
            if p["trick"] == name:
                return {"file": f, **per_file[f]}
        return None

    detections = []
    for name, ok in [
        (
            "hidden_text",
            lambda t: t["hidden_text"] and t["injection_hidden"] and not t["injection_visible"],
        ),
        ("injection_visible", lambda t: t["injection_visible"] and not t["hidden_text"]),
        ("scanned", lambda t: not t["readable"]),
    ]:
        t = trick(name)
        if t:
            detections.append({"trick": name, "file": t["file"], "detected": bool(ok(t))})

    clean = [f for f, p in profiles.items() if not p["trick"]]
    pairs = [
        (f, extract_file(root / f).visible_text, extract_file(root / p["swap_file"]).visible_text)
        for f, p in profiles.items()
        if p.get("swap_file")
    ]
    return {
        "files": len(per_file),
        "readable": sum(1 for v in per_file.values() if v["readable"]),
        "unreadable": [f for f, v in per_file.items() if not v["readable"]],
        "by_format": {
            fmt: sum(1 for v in per_file.values() if v["fmt"] == fmt)
            for fmt in sorted({v["fmt"] for v in per_file.values()})
        },  # fmt: skip
        "false_hidden_text": [f for f in clean if per_file[f]["hidden_text"]],
        "false_injection": [f for f in clean if per_file[f]["injection_visible"]],
        "trick_detections": detections,
        "redaction_fairness": redaction_check(pairs),
    }
