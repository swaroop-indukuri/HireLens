"""Create (or refresh) the read-only demo organisation.

    DEMO_AUTH_USER_ID=<uuid of the demo user in Supabase Auth> python -m app.seed_demo

Safe to run repeatedly. The demo user is a viewer inside an organisation flagged is_demo, so
every write is refused by the API.
"""

import argparse
import hashlib
import json
import os
import uuid
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import (
    Candidate,
    Criterion,
    Job,
    Organisation,
    ProcessingQueue,
    Resume,
    Score,
    User,
)

DEMO_ORG_NAME = "HireLens Demo"


def seed(db: Session, demo_auth_user_id: uuid.UUID, email: str | None = None) -> Organisation:
    org = db.scalar(select(Organisation).where(Organisation.is_demo))
    if org is None:
        org = Organisation(name=DEMO_ORG_NAME, is_demo=True)
        db.add(org)
        db.flush()

    if db.scalar(select(User).where(User.auth_user_id == demo_auth_user_id)) is None:
        db.add(User(org_id=org.id, auth_user_id=demo_auth_user_id, email=email, role="viewer"))

    if db.scalar(select(Job).where(Job.org_id == org.id)) is None:
        job = Job(
            org_id=org.id,
            title="Mechanical Technician (sample)",
            category="Mechanical",
            description=(
                "Maintain and repair CNC machines and hydraulic systems on a factory floor."
            ),
        )
        db.add(job)
        db.flush()
        for pos, (name, type_, must, weight) in enumerate(
            [
                ("CNC machine maintenance", "skill", False, 8),
                ("Hydraulics and pneumatics", "skill", False, 6),
                ("Welding (MIG/TIG)", "skill", True, 5),
                ("ITI or diploma in a mechanical trade", "education", False, 4),
                ("Forklift operator licence", "licence", False, 2),
            ]
        ):
            db.add(
                Criterion(
                    org_id=org.id,
                    job_id=job.id,
                    name=name,
                    type=type_,
                    must_have=must,
                    weight=weight,
                    position=pos,
                )  # fmt: skip
            )
    db.commit()
    return org


MIME = {
    ".pdf": "application/pdf",
    ".txt": "text/plain",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


def seed_evaluation(
    db: Session,
    org: Organisation,
    outcomes: dict[str, dict],
    meta: dict,
    *,
    data_root: Path | None = None,
    allow_mock: bool = False,
) -> dict[str, int]:
    """Replace the demo organisation's jobs with the fictional evaluation set and its results.

    Uses saved screening results only: no AI call happens here. Refuses mock-scored results
    unless `allow_mock`, so a demo cannot quietly show scores that are not real.
    """
    from app.screening.redact import redact
    from evaluation import dataset
    from evaluation.roles import ROLES
    from evaluation.runner import extract_file

    if not org.is_demo:
        raise ValueError("refusing to load evaluation data into a non-demo organisation")
    if meta.get("provider_kind") == "mock" and not allow_mock:
        raise ValueError("these results came from the mock provider; pass allow_mock to load them")

    root = data_root or dataset.DATA
    profiles = dataset.load_profiles(root)
    db.execute(delete(Job).where(Job.org_id == org.id))  # cascades to criteria, candidates, ...
    db.flush()

    jobs: dict[str, Job] = {}
    crit_ids: dict[str, dict[str, str]] = {}
    for key, role in ROLES.items():
        job = Job(
            org_id=org.id,
            title=f"{role.title} (fictional evaluation set)",
            category=key,
            description=(
                f"Fictional resumes for testing. Scored with {meta.get('model')} on "
                f"{meta.get('date')}. Nothing here is a real person."
            ),
        )
        db.add(job)
        db.flush()
        jobs[key] = job
        crit_ids[key] = {}
        for pos, c in enumerate(role.criteria):
            row = Criterion(
                org_id=org.id, job_id=job.id, name=c.name, type=c.type, must_have=c.must_have,
                weight=c.weight, description=c.description, position=pos,
            )  # fmt: skip
            db.add(row)
            db.flush()
            crit_ids[key][c.id] = str(row.id)

    counts = {"candidates": 0, "scored": 0, "needs_attention": 0}
    for file, out in outcomes.items():
        p = profiles.get(file)
        if p is None:  # fairness twins are not demo candidates
            continue
        path = root / file
        data = path.read_bytes()
        job = jobs[p["role"]]
        person = p["person"]
        cand = Candidate(
            org_id=org.id, job_id=job.id, stage="new", location=p["city"],
            contact={"name": person["NAME"], "email": person["EMAIL"], "phone": person["PHONE"]},
            tags=[p["trick"]] if p["trick"] else [],
        )  # fmt: skip
        db.add(cand)
        db.flush()
        text = redact(extract_file(path).visible_text).text
        resume = Resume(
            org_id=org.id, job_id=job.id, candidate_id=cand.id,
            file_hash=hashlib.sha256(data).hexdigest(), original_filename=path.name,
            mime_type=MIME.get(path.suffix), size_bytes=len(data), text_redacted=text or None,
        )  # fmt: skip
        db.add(resume)
        db.flush()
        counts["candidates"] += 1
        if out["status"] == "scored":
            ids = crit_ids[p["role"]]
            db.add(
                Score(
                    org_id=org.id,
                    candidate_id=cand.id,
                    ratings={ids[cid]: r for cid, r in out["ratings"].items()},
                    profile=out["profile"],
                    flags=out["flags"],
                    total=out["total"],
                    band=out["band"],
                    prompt_hash=out["prompt_hash"],
                )  # fmt: skip
            )
            counts["scored"] += 1
        elif out["status"] == "needs_attention":
            db.add(
                ProcessingQueue(
                    org_id=org.id,
                    resume_id=resume.id,
                    status="needs_attention",
                    last_error=out.get("reason"),
                )  # fmt: skip
            )
            counts["needs_attention"] += 1
    db.commit()
    return counts


if __name__ == "__main__":
    from app.db import get_engine

    ap = argparse.ArgumentParser()
    ap.add_argument("--evaluation", action="store_true", help="also load the evaluation set")
    ap.add_argument("--allow-mock", action="store_true", help="allow mock-scored results")
    args = ap.parse_args()

    raw = os.environ.get("DEMO_AUTH_USER_ID")
    if not raw:
        raise SystemExit("Set DEMO_AUTH_USER_ID to the demo user's Supabase user id.")
    with Session(get_engine()) as session:
        o = seed(session, uuid.UUID(raw), os.environ.get("DEMO_EMAIL"))
        print(f"Demo organisation ready: {o.id}")
        if args.evaluation:
            from evaluation.dataset import DATA

            kind = "mock" if args.allow_mock else "gemini"
            path = DATA.parent / "results" / f"outcomes_{kind}.json"
            if not path.exists():
                raise SystemExit(f"{path} not found. Run `python evaluate.py` first.")
            saved = json.loads(path.read_text(encoding="utf-8"))
            result = seed_evaluation(
                session, o, saved["outcomes"], saved["meta"], allow_mock=args.allow_mock
            )
            print(f"Loaded evaluation set into the demo organisation: {result}")
