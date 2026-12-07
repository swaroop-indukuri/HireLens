import json

import pytest

from app.screening.schema import Criterion

RESUME = """Ravi Kumar
Mechanical Technician
Email: ravi.kumar@example.com | Phone: +91 98765 43210
Address: 12 MG Road, Pune
Date of Birth: 04/07/1990
Marital Status: Married

EXPERIENCE
Maintenance Technician, Tata Motors, 2016 - 2022
Performed preventive maintenance on CNC lathes and hydraulic presses.
Welding: MIG and TIG welding certified, ITI Fitter trade.

EDUCATION
ITI Fitter, 2014

LICENCES
Forklift operator licence valid till 2027
"""

Q_CNC = "Performed preventive maintenance on CNC lathes and hydraulic presses."
Q_WELD = "MIG and TIG welding certified"
Q_FORK = "Forklift operator licence valid till 2027"


@pytest.fixture
def resume() -> str:
    return RESUME


@pytest.fixture
def criteria() -> list[Criterion]:
    return [
        Criterion(id="c1", name="CNC maintenance", type="skill", weight=5,
                  description="Maintains CNC machines"),
        Criterion(id="c2", name="Welding", type="skill", must_have=True, weight=3,
                  description="MIG/TIG welding"),
        Criterion(id="c3", name="Forklift licence", type="licence", must_have=True, weight=2,
                  description="Valid forklift licence"),
    ]  # fmt: skip


def ai_reply(ratings: list[dict], profile: dict | None = None, **extra) -> str:
    body = {
        "profile": profile
        or {"skills": [], "experience": [], "education": [], "licences": [], "languages": []},
        "ratings": ratings,
        **extra,
    }
    return json.dumps(body)


def rating(cid: str, r: int, quotes: list[str] | None = None, status: str | None = None) -> dict:
    d: dict = {"criterion_id": cid, "rating": r, "evidence": quotes or []}
    if status:
        d["must_have_status"] = status
    return d


@pytest.fixture
def good_reply() -> str:
    return ai_reply(
        [
            rating("c1", 4, [Q_CNC]),
            rating("c2", 2, [Q_WELD], "met"),
            rating("c3", 0, [], "not_met"),
        ]
    )
