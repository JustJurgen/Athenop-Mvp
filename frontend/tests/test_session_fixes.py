"""Three defects from a real session log (January 2027), each locked with a test.

1. "Download permitted document" passed the click event where the session was expected
   (AttributeError: 'Event' object has no attribute 'api').
2. The browser reported a tab index the navigation bar no longer had, and every later screen
   update failed with "selected_index (4) is out of range".
3. "Copy token" waited ten seconds for a browser that refuses the clipboard, then crashed.
"""

import asyncio
import collections
from types import SimpleNamespace

import flet as ft
from athenop_shared.models import VerifyResponse

from athenop_app import components as ui
from athenop_app import state
from athenop_app.i18n import translate
from athenop_app.views import clinician


class _Page:
    def __init__(self):
        self.tasks = []
        self.services = []
        self.controls = []
        self.width = 1280

    def update(self):
        pass

    def run_task(self, fn, *args, **kwargs):
        self.tasks.append((fn, args))


def _buttons(control, label):
    found, queue = [], collections.deque([control])
    while queue:
        c = queue.popleft()
        content = getattr(c, "content", None)
        queue.extend(getattr(c, "controls", None) or [])
        if isinstance(content, ft.Control):
            queue.append(content)
        if isinstance(c, ft.Button) and content == label:
            found.append(c)
    return found


def _result_session():
    document = SimpleNamespace(
        id="doc-1",
        title="Vaccination record",
        doc_type="VACCINATION_RECORD",
        source="PATIENT",
        source_label="",
        issuer_organisation=None,
        sha256="ab" * 32,
    )
    response = VerifyResponse(result="VERIFIED", reason="CONSENT_ACTIVE", document=document)
    s = SimpleNamespace(
        params={"response": response},
        page=_Page(),
        snacks=[],
        completed=set(),
        cfg=SimpleNamespace(demo_mode=True),
        api=None,
    )
    s.t = lambda key, **kw: translate("en", key, **kw)
    s.mark_step = lambda step: s.completed.add(step)
    s.page_width = lambda: 1280
    s.content_width = lambda maximum=560: 560
    s.snack = lambda message, kind="info": s.snacks.append((message, kind))
    return s


def test_download_button_passes_the_session_not_the_click_event():
    s = _result_session()
    box = ft.Container()
    asyncio.run(clinician.result(s, box))
    (download,) = [b for b in _buttons(box.content, translate("en", "clinician.download"))]
    download.on_click(SimpleNamespace())  # Flet passes the click event as first argument
    ((fn, args),) = s.page.tasks
    assert fn is clinician.download and isinstance(args[0], SimpleNamespace) and args[0] is s
    # ...and the task then really downloads with that session
    saved = []
    s.api = SimpleNamespace(download_document=_async((b"%PDF-1.4 demo", {})))
    s.file_picker = SimpleNamespace(save_file=lambda **kw: saved.append(kw))
    asyncio.run(fn(*args))
    assert saved and saved[0]["file_name"] == "Vaccination record.pdf" and saved[0]["src_bytes"].startswith(b"%PDF")


def test_navigation_bar_falls_back_when_the_browser_reports_a_tab_that_no_longer_exists():
    nav = ui.SafeNavigationBar(selected_index=0)
    nav.destinations = [ft.NavigationBarDestination(icon=ft.Icons.HOME, label=str(i), data=str(i)) for i in range(4)]
    nav.preferred_index = 3
    nav.selected_index = 4  # what the browser of a real session reported
    nav.before_update()
    assert nav.selected_index == 3
    nav.preferred_index = 9
    nav.selected_index = -1
    nav.before_update()
    assert nav.selected_index == 0


def test_an_impossible_tab_index_redraws_the_current_view_instead_of_crashing():
    s = state.Session(_Page())
    s.me = SimpleNamespace(is_patient=False, has_role=lambda role: False)
    s.nav.destinations = [ft.NavigationBarDestination(icon=ft.Icons.HOME, label=str(i), data=str(i)) for i in range(3)]
    drawn = []

    async def render(body=None):
        drawn.append(body)

    s.render = render
    opened = []

    async def go(view, **params):
        opened.append(view)

    s.go = go
    nav = s.nav
    nav.selected_index = 4
    asyncio.run(s._on_nav(SimpleNamespace(control=nav)))
    assert drawn == [None] and opened == []
    # a real tab still navigates
    nav.selected_index = 1
    asyncio.run(s._on_nav(SimpleNamespace(control=nav)))
    assert opened == ["1"] and len(drawn) == 1


class _Clipboard:
    def __init__(self, error=None):
        self.error = error
        self.copied = []

    async def set(self, value):
        if self.error:
            raise self.error
        self.copied.append(value)


def test_copy_token_reports_a_browser_that_refuses_the_clipboard():
    s = state.Session(_Page())
    s.snacks = []
    s.snack = lambda message, kind="info": s.snacks.append((message, kind))
    s.clipboard = _Clipboard(RuntimeError("TimeoutException after 0:00:10: Clipboard(9).set"))
    asyncio.run(s.copy_text("token-123", "patient.copied_snack"))
    assert s.snacks == [(translate("en", "common.clipboard_blocked"), "warn")]
    s.clipboard = _Clipboard()
    asyncio.run(s.copy_text("token-123", "patient.copied_snack"))
    assert s.clipboard.copied == ["token-123"]
    assert s.snacks[-1] == (translate("en", "patient.copied_snack"), "info")


def _async(value):
    return lambda *a, **k: asyncio.sleep(0, result=value)
