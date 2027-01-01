"""Content for the "Investors & public funding" page.

Figures come from the AthenOp subsidy study (December 2026, public programme data
consulted 10 December 2026). They are indicative: programmes, budgets and deadlines
change, and the official page is the only valid source before any application. Nothing
here is a legal opinion or a compliance certification.

Every visible text is a translation key (see `translations/<lang>.py`), so the page
exists in all four languages. Programme names stay in their original language.
"""

# Shown on the home and funding pages. Keep in step with the test suite (README, section Tests).
TESTS_PASSED = 280


def _timeline_entry(n: int) -> dict:
    return {"date": f"funding.tl.{n}.date", "title": f"funding.tl.{n}.title", "text": f"funding.tl.{n}.text"}


# Regulation (EU) 2025/327 as understood in October 2026. Re-check the Official Journal before a contract cites a date.
EHDS_TIMELINE = [_timeline_entry(n) for n in range(1, 7)]


def _route(n: int, name: str, region: str, level: str, source: str, phase: str) -> dict:
    return {
        "name": name,
        "region": f"funding.region.{region}",
        "amount": f"funding.r{n}.amount",
        "chance": f"funding.r{n}.chance",
        "level": level,  # badge colour: ok (realistic), wait (moderate or dependent), no (low)
        "wants": f"funding.r{n}.wants",
        "shows": f"funding.r{n}.shows",
        "source": source,
        "phase": phase,
    }


FUNDING_ROUTES = [
    _route(
        1,
        "VLAIO Innovatieve Starterssteun",
        "flanders",
        "ok",
        "https://www.vlaio.be/en/subsidies/support-innovative-starters",
        "first",
    ),
    _route(2, "EIT Health Headstart", "europe", "wait", "https://eithealth.eu", "first"),
    _route(
        3,
        "VLAIO Ontwikkelingsproject",
        "flanders",
        "ok",
        "https://www.vlaio.be/nl/subsidies-financiering/ontwikkelingsproject",
        "after_pilot",
    ),
    _route(4, "Interreg Vlaanderen-Nederland", "flanders_nl", "wait", "https://interregvlaned.eu", "year_2"),
    _route(
        5,
        "Eurostars (via VLAIO)",
        "international",
        "ok",
        "https://www.vlaio.be/nl/subsidies-financiering/subsidies-voor-ooi-een-internationaal-consortium/netwerken/eu-partnership-innovative-smes-eurostars",
        "year_2",
    ),
    _route(6, "Horizon Europe (health cluster)", "europe", "wait", "https://health.ec.europa.eu", "year_2"),
    _route(7, "EIC Accelerator", "europe", "no", "https://www.eic.accelerator.eu", "later"),
]

SCENARIOS = [
    {
        "name": "funding.scenario.1.name",
        "routes": "funding.scenario.1.routes",
        "covers": "funding.scenario.1.covers",
        "total": "€50k",
    },
    {
        "name": "funding.scenario.2.name",
        "routes": "funding.scenario.2.routes",
        "covers": "funding.scenario.2.covers",
        "total": "≈€250k",
    },
    {
        "name": "funding.scenario.3.name",
        "routes": "funding.scenario.3.routes",
        "covers": "funding.scenario.3.covers",
        "total": "≈€950k",
    },
]
