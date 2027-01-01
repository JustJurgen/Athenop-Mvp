"""App texts: every key exists in all four languages, and every key the code asks for exists."""

import re
from pathlib import Path

from athenop_app.i18n import DEFAULT, LANGUAGES, S, translate

APP = Path(__file__).resolve().parents[1] / "athenop_app"


def test_every_text_has_four_non_empty_languages():
    assert [code for code, _ in LANGUAGES] == ["en", "nl", "fr", "es"]
    for key, row in S.items():
        assert isinstance(row, tuple) and len(row) == 4, key
        assert all(text.strip() for text in row), key


def test_placeholders_are_the_same_in_every_language():
    for key, row in S.items():
        marks = {frozenset(re.findall(r"\{(\w+)\}", text)) for text in row}
        assert len(marks) == 1, key


def test_translate_falls_back_to_english_and_fills_placeholders():
    assert translate("nl", "nav.home") == "Start"
    assert translate("fr", "common.signed_in_as", name="Alex") == "Connecté en tant que Alex"
    assert translate("xx", "nav.home") == "Home"
    assert translate("es", "no.such.key") == "no.such.key"


def test_every_key_used_by_the_app_exists():
    used = set()
    for path in APP.rglob("*.py"):
        code = path.read_text(encoding="utf-8")
        used |= set(re.findall(r'\bt\(\s*"([a-z]+\.[A-Za-z0-9_.]+)"', code))
        used |= set(re.findall(r'ui\.\w+\(\s*t,\s*t\("([a-z]+\.[A-Za-z0-9_.]+)"', code))
    missing = sorted(k for k in used if k not in S)
    assert not missing, missing
    assert len(used) > 150  # the screens really are translated, not just a few labels


def test_server_codes_have_a_translation():
    """Every reason, error and event the server can send has a text in the app."""
    from athenop_shared.enums import ErrorCode, EventType, ReasonCode

    codes = (
        {f"reason.{c.value}" for c in ReasonCode}
        | {f"error.{c.value}" for c in ErrorCode}
        | {f"event.{c.value}" for c in EventType}
    )
    missing = sorted(c for c in codes if c not in S)
    assert not missing, missing


def test_default_language_is_english():
    assert DEFAULT == "en"
    assert S["status.DENIED"][0] == "DENIED" and S["status.DENIED"][1] == "GEWEIGERD"
