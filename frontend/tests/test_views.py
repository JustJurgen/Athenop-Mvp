"""The Revoke button of a permission card must revoke that permission, never another one.

Found by the phone-size demo run: with two active permissions, every Revoke button ran the
handler of the last card (a closure over a name rebound in the loop).
"""

import asyncio
import collections
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import flet as ft

from athenop_app.i18n import translate
from athenop_app.views import patient


def _grant(grant_id: str, title: str):
    request = SimpleNamespace(
        requester=SimpleNamespace(name="Dr. Sam Example"),
        organisation=SimpleNamespace(name="Example Clinic"),
        document=SimpleNamespace(title=title, source_label="Clinic / clinic issued"),
        purpose="TREATMENT",
    )
    return SimpleNamespace(
        id=grant_id, status="ACTIVE", expires_at=datetime.now(UTC) + timedelta(days=1), revoked_at=None, request=request
    )


class _Page:
    def update(self):
        pass

    def run_task(self, fn, *args, **kwargs):
        asyncio.run(fn(*args, **kwargs))


class _Session:
    def __init__(self, grants):
        self.api = SimpleNamespace(list_consents=self._list, revoke_consent=self._revoke)
        self.cfg = SimpleNamespace(demo_mode=False)
        self.page = _Page()
        self.view_name, self.params = "patient_consents", {}
        self._grants = grants
        self.revoked: list[str] = []
        self.snacks = []

    async def _list(self):
        return self._grants

    async def _revoke(self, grant_id):
        self.revoked.append(grant_id)
        for g in self._grants:
            if g.id == grant_id:
                g.status = "REVOKED"

    def t(self, key, **kw):
        return translate("en", key, **kw)

    def page_width(self):
        return self.page.width or 800

    def error_message(self, err):
        return str(err)

    def snack(self, message, kind="info"):
        self.snacks.append(message)

    def mark_step(self, step):
        pass

    async def confirm(self, *args, **kwargs):
        return True

    @asynccontextmanager
    async def busy(self, *controls):
        yield

    async def go(self, *args, **kwargs):
        pass


def _buttons(control, label):
    """All buttons with this label anywhere in the control tree."""
    found = []
    queue = collections.deque([control])
    while queue:  # breadth-first: cards in the order they appear on screen
        c = queue.popleft()
        content = getattr(c, "content", None)
        queue.extend(getattr(c, "controls", None) or [])
        if isinstance(content, ft.Control):
            queue.append(content)
        if isinstance(c, ft.Button) and content == label:  # Flet 1.x: a Button's label is its content
            found.append(c)
    return found


def test_each_revoke_button_revokes_its_own_permission():
    grants = [_grant("grant-newest", "Vaccination record"), _grant("grant-older", "Medication list")]
    s = _Session(grants)
    box = ft.Container()
    asyncio.run(patient.consents(s, box))
    newest, older = _buttons(box.content, "Revoke")
    newest.on_click(None)  # the top card
    assert s.revoked == ["grant-newest"]


def test_show_code_buttons_open_their_own_permission():
    grants = [_grant("grant-newest", "Vaccination record"), _grant("grant-older", "Medication list")]
    s = _Session(grants)
    opened = []

    async def go(view, **params):
        opened.append((view, params.get("id")))

    s.go = go
    box = ft.Container()
    asyncio.run(patient.consents(s, box))
    newest, second = _buttons(box.content, "Show verification code")
    second.on_click(None)
    newest.on_click(None)
    assert [i for _, i in opened] == ["grant-older", "grant-newest"]


def test_linked_patient_row_stacks_on_a_phone_and_stays_on_one_line_on_wide_screens():
    """With the Inter typeface the name and reference wrapped over four lines next to the button on a phone."""
    from athenop_app.views import clinician

    for width, expected in ((390, ft.Column), (1280, ft.Row)):
        s = _Session([])
        s.me = SimpleNamespace(
            full_name="Dr. Sam Example", memberships=[{"organisation_name": "Example Clinic", "is_active": True}]
        )
        s.api = SimpleNamespace(
            list_patients=_async(
                [
                    SimpleNamespace(
                        id="p1",
                        display_name="Alex Example",
                        patient_ref="PAT-DEMO-0001",
                        clinic_patient_ref="AC-1001",
                    )
                ]
            ),
            list_access_requests=_async([]),
        )
        s.page.width = width
        box = ft.Container()
        asyncio.run(clinician.home(s, box))
        cards = [c for c in box.content.controls if isinstance(c, ft.Container)]
        patient_card = cards[0].content
        assert isinstance(patient_card, expected), (width, type(patient_card))


def _async(value):
    """A fake API method: calling it returns an awaitable that answers with `value`."""
    return lambda: asyncio.sleep(0, result=value)
