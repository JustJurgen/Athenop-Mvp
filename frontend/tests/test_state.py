"""The start screen follows the language of the link (?lang=nl) and the language remembered on the device.

Found by the phone run: the splash was drawn before the language was known, so a Dutch visit started in English.
"""

import asyncio
from types import SimpleNamespace

import flet as ft
from athenop_shared.models import PublicConfig

from athenop_app import state
from athenop_app.i18n import translate


class _Query:
    """What Flet exposes as page.query: `to_dict` is a property there, not a method."""

    def __init__(self, query: dict | None):
        self._query = query or {}

    @property
    def to_dict(self) -> dict:
        return self._query


class _Page:
    def __init__(self, query: dict | None):
        self.query = _Query(query)
        self.services: list = []
        self.controls: list = []
        self.width = 390

    def update(self):
        pass


class _Prefs:
    def __init__(self, remembered=None):
        self.remembered = remembered

    async def get(self, key):
        return self.remembered

    async def set(self, key, value):
        self.remembered = value


def _texts(controls) -> list[str]:
    """Every text shown anywhere in a control tree."""
    found, queue = [], list(controls)
    while queue:
        c = queue.pop(0)
        if isinstance(c, ft.Text):
            found.append(c.value)
        queue.extend(getattr(c, "controls", None) or [])
        if isinstance(getattr(c, "content", None), ft.Control):
            queue.append(c.content)
    return found


def _boot(query: dict, remembered=None) -> tuple[state.Session, _Page]:
    page = _Page(query)
    s = state.Session(page)
    s.prefs = _Prefs(remembered)

    async def config():
        return PublicConfig(product="AthenOp", version="", demo_mode=False)

    async def render_login():
        pass  # keep the splash on the fake page, so the test can read which language it used

    s.api = SimpleNamespace(config=config, is_signed_in=False)
    s.render_login = render_login
    asyncio.run(s.boot())
    return s, page


def test_start_screen_uses_the_language_of_the_link():
    s, page = _boot({"lang": "nl"})
    shown = _texts(page.controls)
    assert s.lang == "nl"
    assert translate("nl", "app.tagline") in shown
    assert translate("en", "app.tagline") not in shown


def test_start_screen_uses_the_language_remembered_on_the_device():
    s, page = _boot({}, remembered="fr")
    assert s.lang == "fr"
    assert translate("fr", "app.tagline") in _texts(page.controls)


def test_link_beats_remembered_and_unknown_links_are_ignored():
    s, _ = _boot({"lang": "es"}, remembered="fr")
    assert s.lang == "es"
    s, _ = _boot({"lang": "xx"}, remembered=None)
    assert s.lang == "en"  # the default, never an empty language
