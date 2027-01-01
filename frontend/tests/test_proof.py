"""The proof screens: the signature of a verified document in words, and the audit chain card."""

import asyncio
from types import SimpleNamespace

import flet as ft
from athenop_shared.models import ChainReportView, VerifyResponse

from athenop_app import components as ui
from athenop_app.i18n import translate
from athenop_app.views import admin, clinician


def _texts(control) -> list[str]:
    found, queue = [], [control]
    while queue:
        c = queue.pop(0)
        if isinstance(c, ft.Text):
            found.append(c.value)
        queue.extend(getattr(c, "controls", None) or [])
        if isinstance(getattr(c, "content", None), ft.Control):
            queue.append(c.content)
    return found


def _response(status, signed_by="Example Clinic"):
    document = SimpleNamespace(
        id="d1",
        title="Vaccination record",
        doc_type="VACCINATION_RECORD",
        source="PROVIDER_ISSUED",
        source_label="",
        issuer_organisation=SimpleNamespace(name=signed_by) if signed_by else None,
        sha256="ab" * 32,
    )
    return VerifyResponse(
        result="VERIFIED",
        reason="GRANT_VALID",
        document=document,
        signature_status=status,
        signed_by=signed_by if status == "valid" else None,
        signed_at=None,
        signature_algorithm="Ed25519" if status == "valid" else None,
    )


def _session(response):
    s = SimpleNamespace(params={"response": response}, page=SimpleNamespace(update=lambda: None), completed=set())
    s.t = lambda key, **kw: translate("en", key, **kw)
    s.mark_step = lambda step: s.completed.add(step)
    s.page_width = lambda: 1280
    s.content_width = lambda maximum=560: 560
    s.snack = lambda *a, **k: None
    s.cfg = SimpleNamespace(demo_mode=False)
    return s


def test_result_screen_says_in_words_what_the_signature_proves():
    box = ft.Container()
    asyncio.run(clinician.result(_session(_response("valid")), box))
    texts = _texts(box.content)
    assert translate("en", "clinician.signature") in texts
    assert any(text.startswith("Valid. Signed by Example Clinic") for text in texts)
    assert translate("en", "clinician.signature_note") in texts  # honest about what it is not
    receipt = translate("en", "clinician.signature_receipt")
    assert any(b.content == receipt for b in _buttons(box.content))
    box = ft.Container()
    asyncio.run(clinician.result(_session(_response("unsigned")), box))
    assert translate("en", "clinician.signature_unsigned") in _texts(box.content)


def _buttons(control):
    found, queue = [], [control]
    while queue:
        c = queue.pop(0)
        queue.extend(getattr(c, "controls", None) or [])
        if isinstance(getattr(c, "content", None), ft.Control):
            queue.append(c.content)
        if isinstance(c, (ft.Button, ft.TextButton)):
            found.append(c)
    return found


class _AdminSession:
    def __init__(self, report):
        self.params = {}
        self.page = SimpleNamespace(update=lambda: None, run_task=lambda fn, *a: None)
        self.content = ft.Container()
        self.snacks = []
        self.api = SimpleNamespace(audit_chain=_async(report), list_audit_events=_async([]))

    def t(self, key, **kw):
        return translate("en", key, **kw)

    def snack(self, message, kind="info"):
        self.snacks.append(message)

    def error_message(self, err):
        return str(err)


def _async(value):
    async def get():
        return value

    return get


def test_clinic_events_shows_whether_the_chain_is_intact():
    s = _AdminSession(ChainReportView(ok=True, events=42, own_events=9, head="a" * 64))
    asyncio.run(admin.events(s, s.content))
    texts = _texts(s.content.content)
    assert translate("en", "admin.chain_ok") in texts
    assert translate("en", "admin.chain_detail", events=42, own=9, head="a" * 16 + "…") in texts
    labels = [b.content for b in _buttons(s.content.content)]
    assert translate("en", "admin.chain_export") in labels and translate("en", "admin.chain_verify") in labels

    s = _AdminSession(ChainReportView(ok=False, events=42, own_events=9, head="a" * 64, broken_at=17))
    asyncio.run(admin.events(s, s.content))
    assert translate("en", "admin.chain_broken") in _texts(s.content.content)
    assert translate("en", "admin.chain_broken_detail", seq=17) in _texts(s.content.content)

    s = _AdminSession(ChainReportView(ok=True, events=1, own_events=1, head="b" * 64))
    s.api.audit_chain = _broken()
    asyncio.run(admin.events(s, s.content))  # report unavailable: the events are still listed, no crash
    assert s.params["chain"] is None and isinstance(s.content.content, ft.Column)


def _broken():
    from athenop_shared.rules import ApiError

    async def get():
        raise ApiError("FORBIDDEN", 403, "forbidden")

    return get


def test_safe_navigation_bar_is_used_by_the_session():
    from athenop_app.state import Session

    s = Session(SimpleNamespace(services=[]))
    assert isinstance(s.nav, ui.SafeNavigationBar)
