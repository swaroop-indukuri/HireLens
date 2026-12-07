"""Phrase pools. Bullets start with a verb so they also read as narrative ("{He} maintained...").

solid  -> levels 3 and 4 (and "met" must-haves)
limited-> levels 1 and 2 (and "not met" must-haves: explicit but below the bar)
vague  -> must-haves the resume only hints at ("unclear")
{y} / {m} are filled with years / months for experience-length criteria.
"""

POOLS: dict[str, dict[str, list[str]]] = {
    # ---- software ----
    "s1": {
        "solid": [
            "Built and maintained backend services in Python using Django and Celery",
            "Developed Python microservices with FastAPI that handled order processing",
            "Wrote production Python code for data-ingestion and reporting back ends",
        ],
        "limited": [
            "Used Python for small scripts and one internal Flask tool",
            "Completed Python coursework and a small personal web project",
        ],
    },
    "s2": {
        "solid": [
            "Designed and documented REST APIs consumed by mobile and partner clients",
            "Built JSON HTTP endpoints with versioning, pagination and authentication",
            "Owned the public REST interface of the billing platform",
        ],
        "limited": [
            "Consumed third-party REST APIs in a student project",
            "Added two endpoints to an existing API under supervision",
        ],
    },
    "s3": {
        "solid": [
            "Designed PostgreSQL schemas and tuned slow SQL queries",
            "Wrote complex SQL reports and migrations on MySQL",
            "Modelled relational data and optimised indexes for a high-traffic service",
        ],
        "limited": [
            "Wrote basic SELECT and INSERT queries in coursework",
            "Used an ORM with SQLite in a hobby project",
        ],
    },
    "s4": {
        "solid": [
            "Wrote unit and integration tests with pytest and ran them in a CI pipeline",
            "Raised test coverage from 40% to 85% with automated regression tests",
            "Practised test-driven development across the team's services",
        ],
        "limited": [
            "Wrote a few unit tests for personal projects",
            "Ran tests written by teammates before releases",
        ],
    },
    "s5": {
        "solid": [
            "B.Sc. in Computer Science, Northvale University",
            "B.Tech in Information Technology, Eastbrook Institute of Technology",
            "Bachelor of Engineering in Computer Engineering, Lakemont University",
        ],
        "limited": [
            "Diploma in Computer Applications, Eastbrook Polytechnic",
            "Completed a six-month coding bootcamp",
        ],
    },
    "s6": {
        "solid": [
            "Total professional experience: {y} years in software development",
            "{y} years of experience building software for commercial products",
            "Software developer with {y} years of industry experience",
        ],
        "limited": [
            "Worked {m} months as a junior developer",
            "Completed a {m}-month internship at a software firm",
        ],
        "vague": [
            "Has worked on software projects for several organisations",
            "Experienced in software development across different teams",
        ],
    },
    # ---- mechanical ----
    "m1": {
        "solid": [
            "Maintained and repaired CNC lathes and machining centres, including spindle and tool-changer faults",
            "Performed breakdown repairs on Fanuc-controlled CNC milling machines",
            "Serviced CNC turning centres and calibrated axes to tolerance",
        ],
        "limited": [
            "Assisted senior technicians with CNC machine servicing",
            "Operated CNC machines and reported faults to maintenance",
        ],
    },
    "m2": {
        "solid": [
            "Troubleshot hydraulic presses, leaking cylinders and pneumatic valve faults",
            "Diagnosed and repaired hydraulic power packs and pneumatic circuits",
            "Replaced pumps, seals and hoses on hydraulic lines and pressure-tested them",
        ],
        "limited": [
            "Topped up hydraulic oil and replaced simple pneumatic fittings",
            "Observed hydraulic repairs during apprenticeship",
        ],
    },
    "m3": {
        "solid": [
            "MIG and TIG welding certified (6G), welded stainless and mild steel fixtures",
            "Performed MIG and TIG welding on frames and guards for the plant",
            "Certified welder: TIG on stainless pipe, MIG on structural steel",
        ],
        "limited": [
            "Basic arc welding practice in workshop training, no certification",
            "Observed welding during apprenticeship; not certified",
        ],
        "vague": [
            "Fabrication and metalwork duties in the workshop",
            "Workshop experience including cutting, grinding and fitting",
        ],
    },
    "m4": {
        "solid": [
            "ITI Fitter trade certificate, Northvale Industrial Training Institute",
            "Diploma in Mechanical Engineering, Eastbrook Polytechnic",
            "National Trade Certificate, Machinist trade",
        ],
        "limited": [
            "Completed a three-month short course in workshop practice",
            "Part-time diploma in mechanical engineering in progress",
        ],
    },
    "m5": {
        "solid": [
            "Planned and carried out preventive maintenance schedules for 30 machines",
            "Kept preventive maintenance calendars and lubrication routines, cutting breakdowns by a third",
            "Led weekly preventive maintenance rounds and kept service records",
        ],
        "limited": [
            "Followed the preventive maintenance checklist set by the supervisor",
            "Helped with scheduled lubrication rounds",
        ],
    },
    "m6": {
        "solid": [
            "Forklift operator licence, valid until 2028",
            "Licensed forklift operator (counterbalance and reach truck)",
            "Holds a current forklift operating licence",
        ],
        "limited": [
            "Forklift training completed, licence test pending",
            "Operated pallet jacks and attended forklift training without a licence",
        ],
    },
    # ---- nursing ----
    "n1": {
        "solid": [
            "Registered Nurse, State Nursing Council registration no. NC-48213, valid until 2027",
            "Current nursing registration with the Eastbrook Board of Nursing (active)",
            "Licensed Registered Nurse in good standing with the Nursing and Midwifery Council",
        ],
        "limited": [
            "Nursing registration pending: final-year BSc Nursing student",
            "Registration lapsed in 2023; renewal not yet completed",
        ],
        "vague": [
            "Qualified nurse with a nursing degree",
            "Trained nurse who completed a nursing programme",
        ],
    },
    "n2": {
        "solid": [
            "Administered oral, IM and IV medications and double-checked doses against charts",
            "Prepared and gave scheduled medications to 20 patients per shift",
            "Managed controlled-drug administration and medication reconciliation",
        ],
        "limited": [
            "Assisted nurses on medication rounds under supervision",
            "Learned medication administration during clinical placement",
        ],
    },
    "n3": {
        "solid": [
            "Monitored vital signs, performed head-to-toe assessments and escalated deterioration",
            "Carried out patient assessments and recorded observations using early warning scores",
            "Assessed post-operative patients and documented changes in condition",
        ],
        "limited": [
            "Recorded temperature and blood pressure readings",
            "Helped with basic patient observations",
        ],
    },
    "n4": {
        "solid": [
            "Performed IV cannulation and managed intravenous fluid therapy",
            "Inserted peripheral IV lines and monitored infusion sites",
            "Carried out cannulation, catheterisation and fluid balance charting",
        ],
        "limited": [
            "Observed IV cannulation procedures",
            "Assisted with setting up infusion equipment",
        ],
    },
    "n5": {
        "solid": [
            "Basic Life Support (BLS) certified, renewed 2026",
            "BLS and AED certification (valid)",
            "Holds a current Basic Life Support provider certificate",
        ],
        "limited": [
            "BLS certificate expired in 2022",
            "CPR training attended; certificate not renewed",
        ],
    },
    "n6": {
        "solid": [
            "{y} years of hospital ward experience in medical and surgical wards",
            "Total of {y} years working on inpatient wards",
            "{y} years of nursing experience in a 300-bed hospital",
        ],
        "limited": [
            "{m} months of ward experience as a newly qualified nurse",
            "Clinical placements only; no paid ward experience yet",
        ],
        "vague": ["Has worked in healthcare settings", "Experience in patient care in hospitals"],
    },
    # ---- driver ----
    "d1": {
        "solid": [
            "Valid driving licence (Class C, light commercial vehicles up to 7.5 t), clean",
            "Valid LCV driving licence, covering vans up to 3.5 t",
            "Current licence for light commercial vehicles, renewed 2026",
        ],
        "limited": [
            "Learner's licence only; driving test booked",
            "Licence suspended; reinstatement pending",
        ],
        "vague": ["Experienced van driver", "Drives daily for work and owns a vehicle"],
    },
    "d2": {
        "solid": [
            "Planned daily delivery routes for 40+ drops using map software",
            "Scheduled and re-sequenced deliveries to meet customer time windows",
            "Optimised multi-drop routes, cutting fuel use by 10%",
        ],
        "limited": [
            "Followed routes assigned by dispatch",
            "Used a sat-nav to find delivery addresses",
        ],
    },
    "d3": {
        "solid": [
            "No accidents or traffic violations in six years of professional driving",
            "Safe driving award for three consecutive years",
            "Clean driving record, verified by the fleet manager",
        ],
        "limited": [
            "One minor reversing incident, no injuries",
            "Completed a defensive driving course",
        ],
    },
    "d4": {
        "solid": [
            "Carried out daily vehicle inspections and logged defects before each shift",
            "Checked tyres, fluids and lights and handled basic maintenance such as bulb and wiper changes",
            "Kept the van roadworthy with pre-trip checks, tyre pressure and fluid top-ups",
        ],
        "limited": [
            "Reported vehicle faults to the garage",
            "Washed and refuelled the delivery van",
        ],
    },
    "d5": {
        "solid": [
            "Handled customer queries politely and obtained signed proof of delivery",
            "Collected e-signatures and photo proof of delivery on every drop",
            "Resolved failed-delivery issues directly with customers",
        ],
        "limited": [
            "Handed parcels to customers at the door",
            "Left parcels at reception as instructed",
        ],
    },
    "d6": {
        "solid": [
            "{y} years of delivery driving experience with parcel and grocery fleets",
            "Total of {y} years as a delivery driver",
            "{y} years working as a van delivery driver",
        ],
        "limited": [
            "{m} months as a delivery driver on a seasonal contract",
            "Weekend delivery work for {m} months",
        ],
        "vague": ["Has worked in transport and delivery", "Experience in logistics roles"],
    },
}

KEYWORDS: dict[str, list[str]] = {
    "s1": ["Python", "Django", "FastAPI"], "s2": ["REST APIs", "JSON", "OpenAPI"],
    "s3": ["SQL", "PostgreSQL", "MySQL"], "s4": ["pytest", "unit testing", "CI/CD"],
    "m1": ["CNC", "Fanuc", "machining"], "m2": ["hydraulics", "pneumatics"],
    "m3": ["MIG welding", "TIG welding"], "m5": ["preventive maintenance"],
    "n2": ["medication administration"], "n3": ["vital signs", "patient assessment"],
    "n4": ["IV cannulation"], "d2": ["route planning"], "d4": ["vehicle inspection"],
    "d5": ["customer service"], "d3": ["safe driving"],
}  # fmt: skip

STRENGTH_CLAUSES = [
    "recognised as the team's go-to person for this",
    "trained two new colleagues in this area",
    "named employee of the quarter for this work",
    "rated 'outstanding' in the annual review for this",
]

FILLER_SKILLS = {
    "software": ["Git", "Linux", "Docker", "Agile", "Code review"],
    "mechanical": ["Safety procedures", "Technical drawings", "Measuring instruments", "5S"],
    "nursing": ["Infection control", "Patient charting", "Teamwork", "Compassionate care"],
    "driver": ["Time management", "Map reading", "Cash handling", "Punctuality"],
}

FILLER_BULLETS = {
    "software": [
        "Took part in daily stand-ups and sprint planning",
        "Reviewed teammates' pull requests",
        "Wrote internal documentation for new joiners",
    ],
    "mechanical": [
        "Followed plant safety and lock-out procedures",
        "Kept the work area tidy under the 5S programme",
        "Reported to the shift supervisor at the start of each shift",
    ],
    "nursing": [
        "Attended weekly ward team meetings",
        "Kept patient records accurate and up to date",
        "Followed infection-control procedures",
    ],
    "driver": [
        "Reported to the depot supervisor at the start of each shift",
        "Kept delivery paperwork in order",
        "Arrived on time for every shift",
    ],
}

EMPLOYERS = {
    "software": [
        "Northvale Software Works",
        "Brightpath Digital",
        "Lakemont Systems",
        "Pinecrest Labs",
        "Stonebridge Apps",
    ],
    "mechanical": [
        "Northvale Machine Works",
        "Eastbrook Tooling Ltd",
        "Stonebridge Engineering",
        "Lakemont Fabrication",
        "Pinecrest Manufacturing",
    ],
    "nursing": [
        "Northvale General Hospital",
        "Eastbrook Community Hospital",
        "Lakemont Medical Centre",
        "St. Pinecrest Hospital",
        "Stonebridge Care Home",
    ],
    "driver": [
        "Northvale Parcel Express",
        "Eastbrook Fresh Foods",
        "Lakemont Courier Co.",
        "Pinecrest Logistics",
        "Stonebridge Supplies",
    ],
}

JOB_TITLES = {
    "software": [
        "Software Developer",
        "Backend Developer",
        "Junior Developer",
        "Software Engineer",
    ],
    "mechanical": ["Mechanical Technician", "Maintenance Technician", "Fitter", "Machine Mechanic"],
    "nursing": ["Staff Nurse", "Registered Nurse", "Ward Nurse", "Nurse"],
    "driver": ["Delivery Driver", "Van Driver", "Courier Driver", "Driver"],
}

SUMMARIES = {
    "software": [
        "Developer who enjoys building reliable web services.",
        "Backend-focused programmer looking for a product team.",
        "Software professional with a practical, test-minded approach.",
    ],
    "mechanical": [
        "Hands-on technician who keeps production lines running.",
        "Maintenance professional focused on safety and uptime.",
        "Mechanical tradesperson with a plant-floor background.",
    ],
    "nursing": [
        "Caring nurse committed to safe, patient-centred practice.",
        "Ward nurse who values teamwork and clear documentation.",
        "Dedicated nursing professional seeking a staff nurse position.",
    ],
    "driver": [
        "Reliable driver who takes pride in on-time deliveries.",
        "Careful, punctual driver with a customer-first attitude.",
        "Dependable delivery professional looking for a full-time van role.",
    ],
}
