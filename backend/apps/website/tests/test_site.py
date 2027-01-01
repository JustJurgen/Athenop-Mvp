"""Public website: pages in four languages, the language switch, brand files, the team and the enquiry form."""

import json
import re
from pathlib import Path

import pytest
from apps.website import branding, funding_data
from apps.website.team import team_members, team_problems
from apps.website.translations import TABLES, translate
from django.contrib.staticfiles import finders
from django.test import Client

PAGES = [
    "",
    "how-it-works/",
    "for-clinics/",
    "security-and-privacy/",
    "technology/",
    "investors-and-funding/",
    "about/",
    "demo/",
]
LANGUAGES = ["", "nl/", "fr/", "es/"]
TEMPLATES = Path(__file__).resolve().parents[1] / "templates" / "website"


@pytest.mark.parametrize("path", PAGES)
@pytest.mark.parametrize("lang", LANGUAGES)
def test_page_renders_in_every_language(db, path, lang):
    r = Client().get(f"/{lang}{path}")
    assert r.status_code == 200
    assert b"AthenOp" in r.content
    expected = lang.strip("/") or "en"
    assert f'<html lang="{expected}">'.encode() in r.content


def test_security_headers_on_every_page(db):
    r = Client().get("/")
    assert r["X-Frame-Options"] == "DENY"
    assert "default-src 'self'" in r["Content-Security-Policy"]
    assert r["X-Content-Type-Options"] == "nosniff"
    assert r["Referrer-Policy"] == "same-origin"
    assert b"http://" not in r.content.replace(b"http://www.w3.org", b"")  # no external http resources


def test_health_and_config_are_public_and_secret_free(db):
    c = Client()
    health = c.get("/health/").json()
    assert health["status"] == "ok" and "password" not in str(health)
    config = c.get("/api/config").json()
    assert config["demo_mode"] is True and config["demo_accounts"] == []  # no demo users seeded in this test
    assert config["languages"] == ["en", "nl", "fr", "es"]


def test_api_404_keeps_json_contract(db):
    r = Client().get("/api/does-not-exist")
    assert r.status_code == 404 and r.json()["error"] == "NOT_FOUND"


def test_unknown_page_uses_friendly_error_page(db):
    r = Client().get("/no-such-page")
    assert r.status_code == 404 and b"We could not find that page" in r.content


def test_error_page_follows_the_language_of_the_address(db):
    r = Client().get("/nl/bestaat-niet")
    assert r.status_code == 404 and b"We konden die pagina niet vinden" in r.content


def test_unknown_language_is_not_a_page(db):
    assert Client().get("/it/").status_code == 404


# -- texts --------------------------------------------------------------------------------


def test_translation_tables_have_the_same_keys_and_no_empty_text():
    keys = set(TABLES["en"])
    assert len(keys) > 300
    for code, table in TABLES.items():
        assert set(table) == keys, code
        assert all(str(v).strip() for v in table.values()), code
        for key, value in table.items():
            assert set(re.findall(r"\{(\w+)\}", value)) == set(re.findall(r"\{(\w+)\}", TABLES["en"][key])), (code, key)


def test_translate_falls_back_to_english_and_fills_placeholders():
    assert translate("nl", "nav.how") == "Zo werkt het"
    assert translate("nl", "home.facts.tests.t", n=7) == "7 geautomatiseerde tests"
    assert translate("xx", "nav.how") == "How it works"  # unknown language: English
    assert translate("fr", "does.not.exist") == "does.not.exist"  # only for a key that exists nowhere


def test_every_key_used_by_a_template_exists():
    used = set()
    for name in TEMPLATES.glob("*.html"):
        used |= set(re.findall(r'{%\s*t\s+"([^"]+)"', name.read_text(encoding="utf-8")))
    missing = sorted(k for k in used if k not in TABLES["en"])
    assert not missing, missing


def test_every_key_used_by_the_content_exists():
    used = set()
    for route in funding_data.FUNDING_ROUTES:
        used |= {route["region"], route["amount"], route["chance"], route["wants"], route["shows"]}
    for item in funding_data.EHDS_TIMELINE:
        used |= set(item.values())
    for item in funding_data.SCENARIOS:
        used |= {item["name"], item["routes"], item["covers"]}
    used |= {f"demo.role.{role}{suffix}" for role in ("patient", "clinician", "admin") for suffix in ("", ".s")}
    assert not [k for k in used if k not in TABLES["en"]]


@pytest.mark.parametrize("path", PAGES)
@pytest.mark.parametrize("lang", LANGUAGES)
def test_pages_never_show_a_raw_key_or_an_unfilled_placeholder(db, path, lang):
    content = Client().get(f"/{lang}{path}").content
    assert not re.search(rb"\{[a-z_]+\}", content), re.findall(rb".{30}\{[a-z_]+\}.{30}", content)
    # A translation key that leaked would look like "nav.how" in the page.
    leaked = [k for k in TABLES["en"] if k.encode() in content]
    assert not leaked, leaked


def test_no_debug_text_on_the_site(db):
    for path in PAGES:
        text = Client().get(f"/{path}").content.decode()
        for word in ("TODO", "FIXME", "Lorem ipsum", "Debug"):
            assert word not in text, (path, word)


# -- language switch ----------------------------------------------------------------------


def test_switcher_is_on_every_page_with_four_svg_flags_and_one_active_language(db):
    for lang in LANGUAGES:
        html = Client().get(f"/{lang}").content.decode()
        for code in ("en", "nl", "fr", "es"):
            assert f"/static/flags/{code}.svg" in html
        active = re.findall(r'<a href="/language/(\w+)/[^"]*"[^>]*aria-current="true"', html)
        assert set(active) == {lang.strip("/") or "en"} and len(active) == 3  # header, mobile sheet, footer


def test_a_visit_in_a_language_is_remembered_and_english_addresses_follow(db):
    c = Client()
    assert c.get("/nl/about/").status_code == 200
    assert c.cookies["athenop_lang"].value == "nl"
    r = c.get("/")
    assert r.status_code == 302 and r["Location"] == "/nl/"
    r = c.get("/demo/?x=1")
    assert r.status_code == 302 and r["Location"] == "/nl/demo/?x=1"


def test_switching_back_to_english_sticks(db):
    c = Client()
    c.get("/fr/")
    r = c.get("/language/en/?next=/fr/about/")
    assert r.status_code == 302 and r["Location"] == "/about/"
    assert c.cookies["athenop_lang"].value == "en"
    assert c.get("/").status_code == 200  # English again, no bounce back to French


def test_switch_targets_only_pages_of_this_site(db):
    r = Client().get("/language/nl/?next=//evil.example/x")
    assert r.status_code == 302 and r["Location"] == "/nl/"
    assert Client().get("/language/xx/").status_code == 404


def test_machine_endpoints_are_never_redirected(db):
    c = Client()
    c.get("/nl/")
    assert c.get("/api/config").status_code == 200
    assert c.get("/health/").status_code == 200
    assert c.get("/api/config").headers["Content-Type"].startswith("application/json")


def test_links_follow_the_language_of_the_page(db):
    html = Client().get("/es/demo/").content.decode()
    assert 'href="/es/how-it-works/"' in html
    assert "lang=es" in html and "role=patient" in html
    assert 'hreflang="nl" href="/nl/demo/"' in html


# -- brand files and team -----------------------------------------------------------------


def test_brand_files_are_served_from_the_shared_folder():
    assert finders.find("branding/logo.jpg")
    assert finders.find("branding/mark.svg")
    assert finders.find("flags/en.svg")
    assert finders.find("website/fonts/Inter-latin.woff2")


def test_logo_can_be_replaced_without_code_change(tmp_path, monkeypatch):
    (tmp_path / "branding").mkdir()
    (tmp_path / "branding" / "logo.jpg").write_bytes(b"jpg")
    monkeypatch.setattr(branding, "ASSETS", tmp_path)
    assert branding.logo_url().endswith("branding/logo.jpg")
    (tmp_path / "branding" / "logo.png").write_bytes(b"png")
    assert branding.logo_url().endswith("branding/logo.png")  # a sharper format wins
    assert branding.mark_url().endswith("branding/logo.png")  # no separate mark: the logo is used


def test_team_file_has_twelve_valid_members():
    data = json.loads(Path(__file__).resolve().parents[1].joinpath("team.json").read_text(encoding="utf-8"))
    assert len(data) == 12
    assert team_problems() == []


def test_team_grid_shows_everyone_with_a_placeholder_when_a_photo_is_missing(db):
    html = Client().get("/about/").content.decode()
    assert html.count('class="member tone-') == 12
    assert "Jurgen Paulus" in html and html.count("To be announced") == 11
    assert "Founder and venture lead" in html and "Data protection officer" in html
    assert 'aria-hidden="true">JP<' in html  # initials from the name
    assert html.count("Photo to follow") == 12  # no photo files yet: every card says so for screen readers
    dutch = Client().get("/nl/about/").content.decode()
    assert dutch.count("Wordt aangekondigd") == 11 and "Oprichter en venture lead" in dutch


def test_team_photo_is_found_by_slug_and_format(tmp_path, monkeypatch):
    (tmp_path / "team").mkdir()
    monkeypatch.setattr(branding, "ASSETS", tmp_path)
    assert branding.team_photo_url("jurgen-paulus") is None
    (tmp_path / "team" / "jurgen-paulus.JPG").write_bytes(b"x")  # cameras often write upper-case extensions
    assert (
        branding.team_photo_url("jurgen-paulus") == "/static/team/jurgen-paulus.JPG"
    )  # absolute: also on /nl/, /fr/, /es/


def test_team_roles_fall_back_to_english_for_an_incomplete_entry(monkeypatch):
    import apps.website.team as team

    monkeypatch.setattr(team, "TEAM_FILE", _team_file([{"slug": "x", "name": "X Y", "role": {"en": "Engineer"}}]))
    (member,) = team_members("fr")
    assert member["role"] == "Engineer" and member["initials"] == "XY"
    assert team_problems() == ["entry 1: role missing for nl, fr, es"]


def _team_file(entries):
    import tempfile

    handle, name = tempfile.mkstemp(suffix=".json")
    Path(name).write_text(json.dumps(entries), encoding="utf-8")
    return Path(name)


# -- phone and tablet menu ----------------------------------------------------------------


@pytest.mark.parametrize("lang", LANGUAGES)
@pytest.mark.parametrize("path", PAGES)
def test_menu_sheet_is_a_vertical_list_with_the_pages_the_demo_and_the_languages(db, path, lang):
    """Found in the phone run: the sheet was positioned against the 46 px hamburger button, so every link was
    cut off to a narrow strip. It must belong to the header, list one item per line and offer the languages."""
    html = Client().get(f"/{lang}{path}").content.decode()
    sheet = re.search(r'<nav class="nav-sheet"[^>]*>(.*?)</nav>', html, re.S).group(1)
    links = re.findall(r'^\s*<a (?:class="[^"]*" )?href="(/(?!language/)[^"]+)"[^>]*>(.*?)</a>', sheet, re.M)
    assert len(links) == 7  # six pages plus the demo button
    for href, text in links:
        assert href.startswith(f"/{lang}")  # the menu follows the page's language
        assert re.sub(r"<[^>]+>", "", text).strip()  # a real label, never an empty item
    languages = re.findall(r'<a href="/language/(\w+)/[^"]*"(?: hreflang="\w+")?( aria-current="true")?', sheet)
    assert [code for code, _ in languages] == ["en", "nl", "fr", "es"]
    assert sum(1 for _, active in languages if active) == 1
    assert sheet.count('<img class="lang-flag" src="/static/flags/') == 4  # SVG flags, no emoji
    assert 'class="icon-open"' in html and 'class="icon-close"' in html  # the hamburger turns into a cross


def test_menu_sheet_is_positioned_against_the_header_and_not_against_the_button():
    css = Path(finders.find("website/site.css")).read_text(encoding="utf-8")
    assert re.search(r"details\.header-control\.nav-toggle \{ position: static; \}", css)
    assert re.search(r"\.nav-sheet \{ position: absolute; left: 0; right: 0; top: 100%;", css)
    assert re.search(r"\.nav-sheet a \{[^}]*min-height: 56px;", css)  # large tap targets


def test_menu_closes_on_a_tap_outside_on_the_backdrop_and_on_escape():
    js = Path(finders.find("website/site.js")).read_text(encoding="utf-8")
    assert "!details.contains(event.target)" in js
    assert "event.target === details" in js  # the dimmed backdrop of the phone menu
    assert 'event.key === "Escape"' in js


# -- team ---------------------------------------------------------------------------------


def test_team_grid_has_one_column_on_a_phone_two_on_a_tablet_and_three_on_a_desktop():
    css = Path(finders.find("website/site.css")).read_text(encoding="utf-8")
    assert re.search(r"\.team \{ display: grid; grid-template-columns: minmax\(0, 1fr\);", css)  # phone: one per row
    assert "@media (min-width: 640px) {\n  .team { grid-template-columns: repeat(2, minmax(0, 1fr));" in css
    team_css = css.split("/* Team */")[1].split("/* Forms */")[0]
    assert "@media (min-width: 1024px)" in team_css and "repeat(3, minmax(0, 1fr))" in team_css
    assert "repeat(4, minmax(0, 1fr))" not in team_css  # three per row on a desktop, as asked
    # the photo has a fixed square size, so the page does not shift while images load
    assert re.search(r"\.avatar \{ grid-area: avatar; position: relative; width: 84px; height: 84px;", css)


def test_team_card_shows_the_photo_over_the_initials_and_an_email_link(db, tmp_path, monkeypatch):
    import apps.website.team as team

    (tmp_path / "team").mkdir()
    (tmp_path / "team" / "jurgen-paulus.jpg").write_bytes(b"photo")
    monkeypatch.setattr(branding, "ASSETS", tmp_path)
    entry = {"slug": "jurgen-paulus", "name": "Jurgen Paulus", "role": {"en": "Founder"}, "email": "jurgen@example.org"}
    monkeypatch.setattr(team, "TEAM_FILE", _team_file([entry]))
    html = Client().get("/about/").content.decode()
    card = re.search(r'<li class="member tone-0">(.*?)</li>', html, re.S).group(1)
    assert '<span aria-hidden="true">JP</span>' in card  # the initials stay under the photo
    assert 'src="/static/team/jurgen-paulus.jpg"' in card and card.index("JP") < card.index("<img")
    assert '<a class="mail" href="mailto:jurgen@example.org">jurgen@example.org</a>' in card
    assert "To be announced" not in card


def test_a_photo_is_found_whatever_the_file_name_looks_like(db, tmp_path, monkeypatch):
    """Dropping `Jurgen Paulus.JPG` or `jurgen_paulus.png` into assets/team is enough; no rename needed."""
    (tmp_path / "team").mkdir()
    (tmp_path / "team" / "Jurgen Paulus.JPG").write_bytes(b"photo")
    (tmp_path / "team" / "someone-else.png").write_bytes(b"photo")
    (tmp_path / "team" / "notes.txt").write_text("not a photo")
    monkeypatch.setattr(branding, "ASSETS", tmp_path)
    assert branding.team_photo_url("jurgen-paulus").endswith("team/Jurgen%20Paulus.JPG")
    assert branding.team_photo_url("technical-architect") is None
    (tmp_path / "team" / "jurgen-paulus.jpg").write_bytes(b"exact match wins")
    assert branding.team_photo_url("jurgen-paulus").endswith("team/jurgen-paulus.jpg")


def test_add_team_photo_script_crops_to_a_web_sized_square(tmp_path):
    import importlib.util

    from PIL import Image

    spec = importlib.util.spec_from_file_location(
        "add_team_photo", Path(__file__).resolve().parents[4] / "scripts" / "add_team_photo.py"
    )
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    script.TEAM_DIR = tmp_path / "team"
    wide = tmp_path / "phone.jpg"
    Image.new("RGB", (1600, 1200), (200, 30, 30)).save(wide)
    target = script.process(wide, "jurgen-paulus")
    with Image.open(target) as result:
        assert result.size == (640, 640) and result.format == "JPEG"
    assert target.name == "jurgen-paulus.jpg"


def test_team_card_without_email_has_no_empty_link(db, monkeypatch):
    import apps.website.team as team

    monkeypatch.setattr(team, "TEAM_FILE", _team_file([{"slug": "x", "name": "X Y", "role": {"en": "Engineer"}}]))
    html = Client().get("/about/").content.decode()
    assert "mailto:" not in html and "X Y" in html


def test_placeholder_initials_skip_small_words_and_accents():
    from apps.website.team import _initials

    assert _initials("Délégué à la protection des données") == "DP"
    assert _initials("Klinisch veiligheidsadviseur (deeltijds)") == "KV"
    assert _initials("Jurgen Paulus") == "JP"
    assert _initials("") == "?"


def test_a_team_photo_that_cannot_load_falls_back_to_the_initials():
    """The page has no inline scripts (Content-Security-Policy), so the fallback lives in site.js."""
    js = Path(finders.find("website/site.js")).read_text(encoding="utf-8")
    assert 'querySelectorAll(".avatar img")' in js and "img.remove()" in js


def test_favicon_ico_is_served_from_the_brand_folder():
    r = Client().get("/favicon.ico")
    assert r.status_code == 200 and r["Content-Type"] == "image/x-icon"
    assert b"".join(r.streaming_content) == (branding.ASSETS / "branding" / "favicon.ico").read_bytes()


# -- enquiry form -------------------------------------------------------------------------


def _form_data(**overrides):
    data = {
        "organisation": "Example Practice",
        "name": "Dr. Test",
        "email": "test@example.test",
        "role": "General practitioner",
        "interest": "pilot",
        "message": "We would like a synthetic pilot.",
    }
    data.update(overrides)
    return data


def test_enquiry_is_saved_and_confirms_in_the_page_language(db):
    from apps.website.models import PilotEnquiry

    c = Client()
    c.get("/fr/about/")
    r = c.post("/fr/about/enquiry", _form_data())
    assert r.status_code == 302 and r["Location"] == "/fr/about/"
    assert PilotEnquiry.objects.count() == 1
    assert "Merci. Nous répondons sous deux jours ouvrables." in c.get(r["Location"]).content.decode()


def test_enquiry_form_is_translated_and_shows_translated_errors(db):
    c = Client()
    c.get("/nl/about/")
    page = c.get("/nl/about/").content.decode()
    for dutch in ("Organisatie", "Uw functie", "Een piloot met synthetische gegevens", "Verstuur aanvraag"):
        assert dutch in page, dutch
    r = c.post("/nl/about/enquiry", {})  # empty form
    assert r.status_code == 200
    assert r.content.count(b"Dit veld is verplicht.") >= 4
    assert "Controleer de gemarkeerde velden." in r.content.decode()
    invalid = c.post("/nl/about/enquiry", _form_data(email="nope"))
    assert "Vul een geldig e-mailadres in." in invalid.content.decode()


def test_enquiry_honeypot_rejects_bots(db):
    from apps.website.models import PilotEnquiry

    c = Client()
    c.get("/about/")
    r = c.post("/about/enquiry", _form_data(website="http://spam.example"))
    assert r.status_code == 200 and PilotEnquiry.objects.count() == 0


def test_enquiry_without_csrf_token_is_refused(db):
    r = Client(enforce_csrf_checks=True).post("/about/enquiry", _form_data())
    assert r.status_code == 403


def test_enquiry_rate_limit_per_ip(db):
    from apps.website.models import PilotEnquiry

    c = Client()
    c.get("/about/")
    for _ in range(5):
        assert c.post("/about/enquiry", _form_data()).status_code == 302
    sixth = c.post("/about/enquiry", _form_data())
    assert sixth.status_code == 302 and PilotEnquiry.objects.count() == 5  # refused silently, nothing stored


def test_enquiries_list_requires_staff(db):
    assert Client().get("/staff/enquiries/").status_code == 302  # redirect to admin login


# -- going live ---------------------------------------------------------------------------


def test_production_settings_pass_django_s_deploy_check():
    """The website goes live on a real domain: the production settings must raise no deployment warning."""
    import os
    import secrets
    import subprocess
    import sys

    env = {
        **os.environ,
        "SECRET_KEY": secrets.token_urlsafe(64),
        "ALLOWED_HOSTS": "www.athenop.example,demo.athenop.example",
    }
    manage_py = Path(__file__).resolve().parents[3] / "manage.py"
    result = subprocess.run(
        [sys.executable, str(manage_py), "check", "--deploy", "--settings=config.settings.production"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
        cwd=manage_py.parent,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "no issues" in result.stdout, result.stdout


def test_production_settings_refuse_an_insecure_key_or_wildcard_host():
    import subprocess
    import sys

    manage_py = Path(__file__).resolve().parents[3] / "manage.py"
    for env in (
        {"SECRET_KEY": "insecure-dev", "ALLOWED_HOSTS": "www.athenop.example"},
        {"SECRET_KEY": "k" * 64, "ALLOWED_HOSTS": "*"},
    ):
        result = subprocess.run(
            [sys.executable, str(manage_py), "check", "--settings=config.settings.production"],
            capture_output=True,
            text=True,
            env={**__import__("os").environ, **env},
            check=False,
            cwd=manage_py.parent,
        )
        assert result.returncode != 0 and "RuntimeError" in result.stderr


# -- security page: proof, not claims ------------------------------------------------------


def test_security_page_has_three_stages_a_proof_list_and_the_compliance_pack(db):
    html = Client().get("/security-and-privacy/").content.decode()
    assert html.count('class="dg-stage"') == 3 and html.count('class="dg-num"') == 5  # 1,1,2,3,3
    assert 'aria-label="Diagram: the patient app and the clinic app' in html  # the diagram in words
    assert "What this version proves" in html and "scripts/verify_document_signature.py" in html
    assert "No qualified electronic signature" in html and "No live camera viewfinder yet" in html
    assert "No clinical use" in html  # still honest about what is not claimed
    assert "hash-chained" in html and "Ed25519" in html
    for path in (
        "/static/website/compliance/AthenOp_Compliance_Pack_EN.docx",
        "/static/website/compliance/AthenOp_Compliance_Pack_NL.docx",
    ):
        assert path in html
        response = Client().get(path)
        assert (
            response.status_code == 200
            and response["Content-Type"] == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )  # noqa: E501


def test_the_test_count_on_the_website_is_the_real_count():
    """The site says 'N automated tests'; N must be the number the suite really collects (never more)."""
    import os
    import re
    import subprocess
    import sys

    from apps.website.funding_data import TESTS_PASSED

    root = Path(__file__).resolve().parents[4]
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider"],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTEST_ADDOPTS": ""},
        cwd=root,
        check=False,
    )
    total = sum(int(m.group(2)) for m in re.finditer(r"^(.+?\.py): (\d+)$", result.stdout, re.M))
    assert total > 0, result.stdout[-400:]
    assert TESTS_PASSED == total, (
        f"the website says {TESTS_PASSED} tests, the suite collects {total}: update funding_data.TESTS_PASSED"
    )
