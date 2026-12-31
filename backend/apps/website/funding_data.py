"""Content for the "Investors & public funding" page.

Figures come from the AthenOp subsidy study (December 2026, public programme
data consulted 10 December 2026). They are indicative: programmes, budgets and
deadlines change, and the official page is the only valid source before any
application. Nothing here is a legal opinion or a compliance certification.
"""

# Regulation (EU) 2025/327 as understood in October 2026. Re-check the Official Journal before a contract cites a date.
EHDS_TIMELINE = [
    {"date": "26 Mar 2025", "title": "EHDS Regulation in force", "text": "Regulation (EU) 2025/327 enters into force."},
    {
        "date": "26 Mar 2027",
        "title": "General application",
        "text": "Digital health authorities, health data access bodies and implementing acts must be in place.",
    },
    {
        "date": "26 Mar 2028",
        "title": "EHR system duties",
        "text": "Obligations for manufacturers of electronic health record systems start.",
    },
    {
        "date": "26 Mar 2029",
        "title": "Priority category 1",
        "text": "Patient summary, ePrescription and dispensation must be exchangeable; secondary use becomes permit-based.",
    },
    {
        "date": "~Mar 2030",
        "title": "Identity assurance",
        "text": "Identity assurance is expected to move toward eIDAS high. A wallet sits beside a notified eID, it never replaces it.",
    },
    {
        "date": "26 Mar 2031",
        "title": "Priority category 2",
        "text": "Images, laboratory results and discharge reports follow.",
    },
]

# name, region, amount, indicative chance (study), what evaluators want, what this MVP already shows, source
FUNDING_ROUTES = [
    {
        "name": "VLAIO Innovatieve Starterssteun",
        "region": "Flanders",
        "amount": "€50,000 (fixed) + innovation adviser",
        "chance": "Realistic, 30-45%",
        "wants": "A company under two years old in Flanders, a breakthrough innovation project, a strong team and network, and a project effort of about €70,000.",
        "shows": "A working patient-to-clinician proof with a tamper-evident audit trail, framed as compliance and interoperability tooling on top of Vitalink, CoZo and mynexuzhealth.",
        "source": "https://www.vlaio.be/en/subsidies/support-innovative-starters",
        "phase": "First",
    },
    {
        "name": "EIT Health Headstart",
        "region": "Europe",
        "amount": "Up to €50,000",
        "chance": "Moderate, 20-35%",
        "wants": "Market validation of a health innovation by a small company, with visibility in the EIT Health network.",
        "shows": "A synthetic pilot that is safe to run with any clinic: deny-by-default access, explicit UNKNOWN state, revocation that works immediately.",
        "source": "https://eithealth.eu",
        "phase": "First",
    },
    {
        "name": "VLAIO Ontwikkelingsproject",
        "region": "Flanders",
        "amount": "25-50% of project costs, €25,000 to €3,000,000",
        "chance": "Realistic, 45-60% after pilot evidence",
        "wants": "Work packages, milestones and a measured pilot result.",
        "shows": "The 5-minute demo script and its acceptance tests (T01-T25) are the first work packages: request, approve, verify, revoke, audit.",
        "source": "https://www.vlaio.be/nl/subsidies-financiering/ontwikkelingsproject",
        "phase": "After pilot",
    },
    {
        "name": "Interreg Vlaanderen-Nederland",
        "region": "Flanders + Netherlands",
        "amount": "Up to 50% of project costs; €100,000-250,000 project share",
        "chance": "Moderate-high, 40-60%",
        "wants": "A cross-border project with a Dutch care partner.",
        "shows": "Belgium-first design with Dutch expansion built in: MedMij-aware positioning, pilot languages, no rogue personal health environment.",
        "source": "https://interregvlaned.eu",
        "phase": "Year 2",
    },
    {
        "name": "Eurostars (via VLAIO)",
        "region": "International",
        "amount": "Flemish ceiling €500,000 per project; €200,000-250,000 share",
        "chance": "Realistic, 35-45%",
        "wants": "An SME-led research project with a foreign partner.",
        "shows": "Clear research questions that stay out of the MVP on purpose: minimal-disclosure proofs, formal privacy analysis with a knowledge institution.",
        "source": "https://www.vlaio.be/nl/subsidies-financiering/subsidies-voor-ooi-een-internationaal-consortium/netwerken/eu-partnership-innovative-smes-eurostars",
        "phase": "Year 2",
    },
    {
        "name": "Horizon Europe (health cluster)",
        "region": "Europe",
        "amount": "€150,000-300,000 partner share",
        "chance": "Dependent, 20-40%",
        "wants": "A role as technology partner in an existing consortium.",
        "shows": "Interoperability direction (FHIR adapter boundary) and a consent-evidence layer that complements national systems instead of replacing them.",
        "source": "https://health.ec.europa.eu",
        "phase": "Year 2",
    },
    {
        "name": "EIC Accelerator",
        "region": "Europe",
        "amount": "Grant up to €2,500,000",
        "chance": "Low now, 5-8%; higher after a paying pilot",
        "wants": "TRL 6-8 with clinical validation and revenue evidence.",
        "shows": "Not yet. Apply only after a running, paying pilot.",
        "source": "https://www.eic.accelerator.eu",
        "phase": "Later",
    },
]

SCENARIOS = [
    {
        "name": "Conservative, year 1",
        "routes": "VLAIO Innovatieve Starterssteun",
        "total": "€50k",
        "covers": "Covers the lean start-up path of €28-62k",
    },
    {
        "name": "Base, year 1-2",
        "routes": "Starterssteun + EIT Health Headstart + development project (≈€150k)",
        "total": "≈€250k",
        "covers": "1.75× the one-developer budget (€142.5k)",
    },
    {
        "name": "Ambitious, year 2-3",
        "routes": "Base + Eurostars (€250k) + Interreg (€150k) + Horizon share (€300k)",
        "total": "≈€950k",
        "covers": "4.1× the two-developer budget (€232.5k)",
    },
]
