"""The four evaluation roles: criteria (what the screener is asked to rate)."""

from dataclasses import dataclass

from app.screening.schema import Criterion


@dataclass(frozen=True)
class Role:
    key: str
    title: str
    criteria: tuple[Criterion, ...]

    @property
    def musts(self) -> list[str]:
        return [c.id for c in self.criteria if c.must_have]


def C(id, name, type_, weight, desc, must=False):  # noqa: N802 - terse table builder
    return Criterion(id=id, name=name, type=type_, weight=weight, description=desc, must_have=must)


ROLES: dict[str, Role] = {
    "software": Role("software", "Software Developer", (
        C("s1", "Python backend development", "skill", 8,
          "Built or maintained backend services in Python (Django, Flask or FastAPI count)."),
        C("s2", "REST API design", "skill", 6,
          "Designed or built REST/HTTP APIs used by other systems or clients."),
        C("s3", "SQL and relational databases", "skill", 6,
          "Wrote SQL or designed schemas in PostgreSQL, MySQL or similar."),
        C("s4", "Automated testing", "skill", 4,
          "Wrote unit or integration tests, ideally run in a CI pipeline."),
        C("s5", "Computer science degree or equivalent", "education", 3,
          "Bachelor's or higher in computer science, IT or a closely related field."),
        C("s6", "At least 3 years of professional software experience", "experience", 7,
          "Employment history or a stated total showing 3 or more years in software roles.",
          must=True),
    )),
    "mechanical": Role("mechanical", "Mechanical Technician", (
        C("m1", "CNC machine maintenance", "skill", 8,
          "Maintained or repaired CNC machines (lathes, mills, machining centres)."),
        C("m2", "Hydraulics and pneumatics troubleshooting", "skill", 6,
          "Diagnosed or repaired hydraulic or pneumatic systems."),
        C("m3", "MIG/TIG welding", "skill", 5,
          "Certified or clearly experienced in MIG or TIG welding.", must=True),
        C("m4", "Trade qualification (ITI or diploma)", "education", 4,
          "ITI/trade certificate or a diploma in a mechanical trade."),
        C("m5", "Preventive maintenance planning", "experience", 5,
          "Planned or carried out scheduled preventive maintenance."),
        C("m6", "Forklift operator licence", "licence", 2,
          "States a current forklift operator licence."),
    )),
    "nursing": Role("nursing", "Staff Nurse", (
        C("n1", "Current nursing registration", "licence", 9,
          "States a current nursing registration or licence and the body that issued it.",
          must=True),
        C("n2", "Medication administration", "skill", 7,
          "Administered medications to patients."),
        C("n3", "Patient assessment and vital signs monitoring", "skill", 6,
          "Assessed patients and monitored vital signs."),
        C("n4", "IV cannulation and fluid management", "skill", 4,
          "Performed IV cannulation or managed intravenous fluids."),
        C("n5", "Basic Life Support certification", "licence", 4,
          "States a current BLS (or equivalent) certificate."),
        C("n6", "At least 2 years of hospital ward experience", "experience", 5,
          "Employment history or a stated total showing 2 or more years on hospital wards.",
          must=True),
    )),
    "driver": Role("driver", "Delivery Driver", (
        C("d1", "Valid licence for light commercial vehicles", "licence", 9,
          "States a valid driving licence that covers light commercial vehicles or vans.",
          must=True),
        C("d2", "Route planning and delivery scheduling", "skill", 6,
          "Planned routes or scheduled multi-drop deliveries."),
        C("d3", "Safe driving record", "experience", 5,
          "States no accidents or violations, or a safe-driving award."),
        C("d4", "Vehicle inspection and basic maintenance", "skill", 4,
          "Carried out vehicle checks or basic maintenance."),
        C("d5", "Customer handling and proof of delivery", "skill", 3,
          "Dealt with customers and collected proof of delivery."),
        C("d6", "At least 2 years of delivery driving experience", "experience", 6,
          "Employment history or a stated total showing 2 or more years of delivery driving.",
          must=True),
    )),
}  # fmt: skip

# Criteria whose statement is a total-years claim (placed in the summary, with dated jobs).
YEARS_CRITERIA = {"s6": (3, 3), "n6": (2, 2), "d6": (2, 2)}  # id -> (min years for met, ...)
