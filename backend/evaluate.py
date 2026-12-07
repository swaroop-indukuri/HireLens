"""One command, one report.

    python evaluate.py                       # real model (needs GEMINI_API_KEY)
    python evaluate.py --provider mock       # free harness check, NOT evidence
    python evaluate.py --offline             # only the checks that need no AI
    python evaluate.py --max-calls 40        # stop after 40 real calls; run again to continue

Safe to stop and restart: every AI reply is cached on disk, so nothing is paid for twice.
"""

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

from app.config import get_settings
from app.screening.gemini import GeminiProvider
from app.screening.provider import DailyLimitReached, LLMProvider, MockProvider
from app.screening.resilience import CachingProvider, ThrottledProvider
from evaluation import dataset, fairness, metrics, report, runner
from evaluation.offline import offline_checks

ROOT = Path(__file__).resolve().parents[1]
RESULTS = Path(__file__).parent / "evaluation" / "results"


class BudgetProvider:
    """Stops with DailyLimitReached after N real calls (for --max-calls)."""

    def __init__(self, inner: LLMProvider, max_calls: int):
        self.inner, self.max_calls, self.used = inner, max_calls, 0

    def complete_json(self, *, system: str, user: str) -> str:
        if self.used >= self.max_calls:
            raise DailyLimitReached(f"--max-calls {self.max_calls} reached")
        self.used += 1
        return self.inner.complete_json(system=system, user=user)


def build_provider(kind: str, max_calls: int | None):
    settings = get_settings()
    if kind == "mock":
        return MockProvider(), {"kind": "mock", "model": "mock-keyword"}, None
    if not settings.gemini_api_key:
        sys.exit(
            "GEMINI_API_KEY is not set. Set it in your terminal (never in a committed file), "
            "or use --provider mock for a free harness check, or --offline."
        )
    inner: LLMProvider = GeminiProvider(settings.gemini_api_key, settings.gemini_model)
    if max_calls is not None:
        inner = BudgetProvider(inner, max_calls)
    throttled = ThrottledProvider(inner, settings.ai_requests_per_minute)
    safe = "".join(ch if ch.isalnum() or ch in "-._" else "_" for ch in settings.gemini_model)
    cached = CachingProvider(throttled, RESULTS / f"cache_{safe}.jsonl", settings.gemini_model)
    return cached, {"kind": "gemini", "model": settings.gemini_model}, (throttled, cached)


def progress(n: int, total: int, msg: str) -> None:
    print(f"[{n:>3}/{total}] {msg}", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--provider", choices=["gemini", "mock"], default="gemini")
    ap.add_argument("--offline", action="store_true", help="only checks that need no AI")
    ap.add_argument("--roles", nargs="*", choices=list(dataset.BASE), help="limit to some roles")
    ap.add_argument("--max-calls", type=int, help="stop after this many real AI calls")
    ap.add_argument(
        "--no-fairness-ai", action="store_true", help="skip the real-model fairness run"
    )
    ap.add_argument("--regenerate", action="store_true", help="rewrite the dataset files first")
    ap.add_argument("--no-readme", action="store_true", help="do not touch README.md")
    args = ap.parse_args()

    if args.regenerate or not (dataset.DATA / "labels.csv").exists():
        dataset.write_all()
    labels = dataset.load_labels()
    profiles = dataset.load_profiles()
    if args.roles:
        labels = [x for x in labels if x["role"] in args.roles]
    root = dataset.DATA

    print("Offline checks (no AI) ...", flush=True)
    off = offline_checks(
        root, {f: p for f, p in profiles.items() if f in {x["file"] for x in labels}}
    )
    rf = off["redaction_fairness"]
    print(
        f"  readable {off['readable']}/{off['files']} | fairness pairs identical after redaction "
        f"{rf['byte_identical']}/{rf['pairs']} | tricks detected "
        f"{sum(d['detected'] for d in off['trick_detections'])}/{len(off['trick_detections'])}"
    )
    if args.offline:
        print(json.dumps({k: v for k, v in off.items() if k != "redaction_fairness"}, indent=1))
        return 0

    provider, pmeta, stats = build_provider(args.provider, args.max_calls)
    outcomes: dict[str, dict] = {}
    items = [(x["file"], x["role"]) for x in labels]
    print(f"Screening {len(items)} resumes with {pmeta['kind']}/{pmeta['model']} ...", flush=True)
    complete = runner.screen_many(root, items, provider, outcomes, on_progress=progress)

    # Fairness: only pairs whose redacted text still differs need an AI comparison.
    fa_results: dict[str, dict] = {}
    if complete and not args.no_fairness_ai:
        role_of = {x["file"]: x["role"] for x in labels}
        todo = [f for f in rf["needs_ai_check"] if f in role_of]
        swap_items = [(profiles[f]["swap_file"], role_of[f]) for f in todo]
        print(f"Fairness: comparing {len(swap_items)} non-identical pairs ...", flush=True)
        complete = runner.screen_many(root, swap_items, provider, outcomes, on_progress=progress)
        for f in todo:
            sw = outcomes.get(profiles[f]["swap_file"])
            if sw is not None and f in outcomes:
                fa_results[f] = fairness.compare_outcomes(outcomes[f], sw)

    rows = metrics.join_rows(labels, outcomes)
    by_role = {k: [r for r in rows if r["role"] == k] for k in dataset.BASE
               if not args.roles or k in args.roles}  # fmt: skip
    summary = {
        "meta": {
            "date": dt.date.today().isoformat(),
            "provider_kind": pmeta["kind"],
            "model": pmeta["model"],
            "total": len(items),
            "screened": len(rows),
            "complete": complete,
            "calls_made": stats[0].calls
            if stats
            else sum(r.get("ai_calls", 0) for r in outcomes.values()),
            "cache_hits": stats[1].hits if stats else 0,
        },  # fmt: skip
        "label_edits": sum(1 for r in labels if r["expected_band"] != r["generated_band"]),
        "roles": {k: metrics.role_metrics(v) for k, v in by_role.items()},
        "misses": {k: metrics.biggest_misses(v) for k, v in by_role.items()},
        "tricks": report.trick_verdicts(rows),
        "fairness": {
            "redaction": rf,
            "ai": fairness.summarise_ai_check(list(fa_results.values())),
            "ai_pairs": fa_results,
        },
        "offline": {k: v for k, v in off.items() if k != "redaction_fairness"},
    }
    RESULTS.mkdir(parents=True, exist_ok=True)
    runner.save_outcomes(RESULTS / f"outcomes_{pmeta['kind']}.json", outcomes, summary["meta"])
    (RESULTS / f"summary_{pmeta['kind']}.json").write_text(
        json.dumps(summary, indent=1, default=str), encoding="utf-8"
    )

    md = report.build_markdown(summary)
    if pmeta["kind"] == "mock":
        out = RESULTS / "report_mock.md"
        out.write_text(md, encoding="utf-8")
        print(f"\nMOCK report written to {out} (README not updated: mock numbers are not evidence)")
    else:
        out = ROOT / "docs" / "EVALUATION.md"
        out.parent.mkdir(exist_ok=True)
        out.write_text(md, encoding="utf-8")
        if not args.no_readme:
            report.update_readme(
                ROOT / "README.md", report.readme_block(summary, "docs/EVALUATION.md")
            )
        print(f"\nReport written to {out}")
    if not complete:
        left = len(items) - len(rows)
        print(
            f"INCOMPLETE: {left} resumes (or fairness pairs) not screened yet. "
            "Run the same command again later to continue; nothing is repeated."
        )
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
