"""Create (or refresh) the read-only demo organisation.

    DEMO_AUTH_USER_ID=<uuid of the demo user in Supabase Auth> python -m app.seed_demo

Safe to run repeatedly. The demo user is a viewer inside an organisation flagged is_demo, so
every write is refused by the API.
"""

import os
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Criterion, Job, Organisation, User

DEMO_ORG_NAME = "HireLens Demo"


def seed(db: Session, demo_auth_user_id: uuid.UUID, email: str | None = None) -> Organisation:
    org = db.scalar(select(Organisation).where(Organisation.is_demo))
    if org is None:
        org = Organisation(name=DEMO_ORG_NAME, is_demo=True)
        db.add(org)
        db.flush()

    if db.scalar(select(User).where(User.auth_user_id == demo_auth_user_id)) is None:
        db.add(
            User(org_id=org.id, auth_user_id=demo_auth_user_id, email=email, role="viewer")
        )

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
                    org_id=org.id, job_id=job.id, name=name, type=type_, must_have=must,
                    weight=weight, position=pos,
                )  # fmt: skip
            )
    db.commit()
    return org


if __name__ == "__main__":
    from app.db import get_engine

    raw = os.environ.get("DEMO_AUTH_USER_ID")
    if not raw:
        raise SystemExit("Set DEMO_AUTH_USER_ID to the demo user's Supabase user id.")
    with Session(get_engine()) as session:
        o = seed(session, uuid.UUID(raw), os.environ.get("DEMO_EMAIL"))
        print(f"Demo organisation ready: {o.id}")
