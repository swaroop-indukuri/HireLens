"""Seed role templates. A template is only a starting point: the user edits before saving."""

from copy import deepcopy

# (name, type, must_have, weight, description)
_T = {
    "software_developer": (
        "Software Developer",
        "software",
        "Builds and maintains software. Replace this with the real job description.",
        [
            (
                "Python backend development",
                "skill",
                False,
                8,
                "Built or maintained backend services in Python (Django, Flask or FastAPI count).",
            ),
            (
                "REST API design",
                "skill",
                False,
                6,
                "Designed or built REST/HTTP APIs used by other systems or clients.",
            ),
            (
                "SQL and relational databases",
                "skill",
                False,
                6,
                "Wrote SQL or designed schemas in PostgreSQL, MySQL or similar.",
            ),
            (
                "Automated testing",
                "skill",
                False,
                4,
                "Wrote unit or integration tests, ideally run in a CI pipeline.",
            ),
            (
                "Computer science degree or equivalent",
                "education",
                False,
                3,
                "Bachelor's or higher in computer science, IT or a closely related field.",
            ),
            (
                "At least 3 years of professional software experience",
                "experience",
                True,
                7,
                "Employment history or a stated total showing 3 or more years in software roles.",
            ),
        ],
    ),
    "mechanical_technician": (
        "Mechanical Technician",
        "mechanical",
        "Maintains and repairs machines on the shop floor. Replace this with the real description.",
        [
            (
                "CNC machine maintenance",
                "skill",
                False,
                8,
                "Maintained or repaired CNC machines (lathes, mills, machining centres).",
            ),
            (
                "Hydraulics and pneumatics troubleshooting",
                "skill",
                False,
                6,
                "Diagnosed or repaired hydraulic or pneumatic systems.",
            ),
            (
                "MIG/TIG welding",
                "skill",
                True,
                5,
                "Certified or clearly experienced in MIG or TIG welding.",
            ),
            (
                "Trade qualification (ITI or diploma)",
                "education",
                False,
                4,
                "ITI/trade certificate or a diploma in a mechanical trade.",
            ),
            (
                "Preventive maintenance planning",
                "experience",
                False,
                5,
                "Planned or carried out scheduled preventive maintenance.",
            ),
            (
                "Forklift operator licence",
                "licence",
                False,
                2,
                "States a current forklift operator licence.",
            ),
        ],
    ),
    "staff_nurse": (
        "Staff Nurse",
        "healthcare",
        "Provides ward nursing care. Replace this with the real job description.",
        [
            (
                "Current nursing registration",
                "licence",
                True,
                9,
                "States a current nursing registration or licence and the body that issued it.",
            ),
            (
                "Medication administration",
                "skill",
                False,
                7,
                "Administered medications to patients.",
            ),
            (
                "Patient assessment and vital signs monitoring",
                "skill",
                False,
                6,
                "Assessed patients and monitored vital signs.",
            ),
            (
                "IV cannulation and fluid management",
                "skill",
                False,
                4,
                "Performed IV cannulation or managed intravenous fluids.",
            ),
            (
                "Basic Life Support certification",
                "licence",
                False,
                4,
                "States a current BLS (or equivalent) certificate.",
            ),
            (
                "At least 2 years of hospital ward experience",
                "experience",
                True,
                5,
                "Employment history or a stated total showing 2 or more years on hospital wards.",
            ),
        ],
    ),
    "delivery_driver": (
        "Delivery Driver",
        "driver",
        "Delivers goods on scheduled routes. Replace this with the real job description.",
        [
            (
                "Valid licence for light commercial vehicles",
                "licence",
                True,
                9,
                "States a valid driving licence that covers light commercial vehicles or vans.",
            ),
            (
                "Route planning and delivery scheduling",
                "skill",
                False,
                6,
                "Planned routes or scheduled multi-drop deliveries.",
            ),
            (
                "Safe driving record",
                "experience",
                False,
                5,
                "States no accidents or violations, or a safe-driving award.",
            ),
            (
                "Vehicle inspection and basic maintenance",
                "skill",
                False,
                4,
                "Carried out vehicle checks or basic maintenance.",
            ),
            (
                "Customer handling and proof of delivery",
                "skill",
                False,
                3,
                "Dealt with customers and collected proof of delivery.",
            ),
            (
                "At least 2 years of delivery driving experience",
                "experience",
                True,
                6,
                "Employment history or a stated total showing 2 or more years of delivery driving.",
            ),
        ],
    ),
    "sales_executive": (
        "Sales Executive",
        "sales",
        "Sells to new and existing customers. Replace this with the real job description.",
        [
            (
                "Proven sales targets achieved",
                "experience",
                True,
                9,
                "States targets, quotas or revenue achieved, ideally with numbers.",
            ),
            (
                "B2B or B2C lead generation",
                "skill",
                False,
                6,
                "Found new customers through calls, visits, events or online channels.",
            ),
            (
                "Negotiation and closing deals",
                "skill",
                False,
                6,
                "Negotiated terms and closed deals or renewals.",
            ),
            (
                "CRM tools",
                "skill",
                False,
                4,
                "Used a CRM such as Salesforce, HubSpot or Zoho to track leads.",
            ),
            (
                "Communication in the local business language",
                "language",
                False,
                5,
                "Shows fluent written communication or the languages used with clients.",
            ),
            (
                "At least 2 years of sales experience",
                "experience",
                False,
                5,
                "Employment history or a stated total showing 2 or more years in sales roles.",
            ),
        ],
    ),
    "accountant": (
        "Accountant",
        "office",
        "Keeps books and prepares statements and returns. Replace this with the real description.",
        [
            (
                "Accounting qualification",
                "education",
                True,
                8,
                "Degree in commerce or accounting, or a professional qualification (CA, ACCA).",
            ),
            (
                "Accounting software (Tally, SAP, QuickBooks or similar)",
                "skill",
                False,
                7,
                "Maintained books in accounting software.",
            ),
            (
                "GST, VAT or income tax filing",
                "skill",
                False,
                6,
                "Prepared or filed indirect or direct tax returns.",
            ),
            (
                "Bank reconciliation and ledger maintenance",
                "skill",
                False,
                5,
                "Reconciled bank statements and maintained ledgers.",
            ),
            (
                "Financial statements and month-end close",
                "experience",
                False,
                5,
                "Prepared financial statements or ran the month-end close.",
            ),
            (
                "Advanced Excel",
                "skill",
                False,
                3,
                "Used pivot tables, lookups or macros for reporting.",
            ),
        ],
    ),
}


def _build() -> dict[str, dict]:
    out = {}
    for key, (title, category, description, crits) in _T.items():
        out[key] = {
            "key": key,
            "title": title,
            "category": category,
            "description": description,
            "criteria": [
                {"name": n, "type": t, "must_have": m, "weight": w, "description": d}
                for (n, t, m, w, d) in crits
            ],
        }
    return out


TEMPLATES = _build()


def list_templates() -> list[dict]:
    return deepcopy(list(TEMPLATES.values()))
