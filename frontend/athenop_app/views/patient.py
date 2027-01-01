"""Patient screens: home, inbox, request decision, permissions (QR), activity."""

from __future__ import annotations

from datetime import UTC, datetime

import flet as ft
from athenop_shared.enums import Decision
from athenop_shared.models import AccessRequestView, ConsentGrantView
from athenop_shared.rules import ApiError

from .. import components as ui
from .. import config as C
from ..i18n import S
from ..state import DEMO_STEPS, Session


def _purpose(t, code: str) -> str:
    key = f"purpose.{code}"
    return t(key) if key in S else code.replace("_", " ").title()


def _doctype(t, code: str) -> str:
    key = f"doctype.{code}"
    return t(key) if key in S else code.replace("_", " ").title()


def _grant_badge(t, g: ConsentGrantView) -> ft.Control:
    now = datetime.now(UTC)
    if g.status == "REVOKED":
        return ui.status_badge("revoked", t("status.REVOKED"))
    if g.expires_at <= now:
        return ui.status_badge("expired", t("status.EXPIRED"))
    return ui.status_badge("active", t("status.ACTIVE"))


def _request_badge(t, status: str) -> ft.Control:
    kind = status.lower() if status != "APPROVED" else "active"
    return ui.status_badge(kind, t(f"status.{status}") if f"status.{status}" in S else status.title())


def _guide(s: Session) -> ft.Control:
    """Demo script progress. Shown only in demo mode; harmless in real use (hidden)."""
    if not s.cfg.demo_mode:
        return ft.Container(height=0)
    rows = []
    for key in DEMO_STEPS:
        done = key in s.completed
        rows.append(
            ft.Row(
                [
                    ft.Icon(
                        ft.Icons.CHECK_CIRCLE if done else ft.Icons.RADIO_BUTTON_UNCHECKED,
                        color=C.GREEN if done else C.MUTED,
                        size=18,
                    ),
                    ft.Text(
                        s.t(key),
                        size=13,
                        color=C.INK if done else C.MUTED,
                        weight=ft.FontWeight.W_600 if done else ft.FontWeight.NORMAL,
                        expand=True,
                    ),
                ],
                spacing=8,
            )
        )
    return ui.card(
        ft.Column(
            [
                ui.section(s.t("demo.script")),
                *rows,
                ui.text(s.t("demo.next", step=s.step_hint()), size=12, color=C.TEAL, weight=ft.FontWeight.W_600),
            ],
            spacing=4,
        ),
        bgcolor=C.TEAL_LIGHT,
        border_color=None,
    )


# --------------------------------------------------------------------------- home


async def home(s: Session, box: ft.Container) -> None:
    t = s.t
    docs, requests, consents = await _gather(s)
    pending = [r for r in requests if r.status == "PENDING"]
    active = [g for g in consents if g.status == "ACTIVE" and g.expires_at > datetime.now(UTC)]

    items: list[ft.Control] = [
        ft.Row(
            [ui.title(t("patient.my_documents")), ui.status_badge("info", t("patient.documents_count", n=len(docs)))],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        ),
        *([_document_row(s, d) for d in docs] or [ui.empty_state(ft.Icons.FOLDER, t("patient.no_documents"))]),
        ui.divider(),
        ft.Row(
            [
                ui.title(t("patient.sharing")),
                ui.status_badge("pending", t("patient.open_requests_count", n=len(pending)))
                if pending
                else ui.status_badge("info", t("patient.no_open_requests")),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        ),
        _summary_row(
            s,
            ft.Icons.INBOX,
            t("patient.summary.requests"),
            t("patient.summary.requests_s", n=len(pending)),
            "patient_inbox",
        ),
        _summary_row(
            s,
            ft.Icons.QR_CODE,
            t("patient.summary.permissions"),
            t("patient.summary.permissions_s", n=len(active)),
            "patient_consents",
        ),
        _summary_row(
            s, ft.Icons.HISTORY, t("patient.summary.activity"), t("patient.summary.activity_s"), "patient_activity"
        ),
    ]
    if s.cfg.demo_mode:
        items += [ui.divider(), _guide(s)]
    box.content = ft.Column(items, spacing=10, scroll=ft.ScrollMode.AUTO, expand=True)
    s.page.update()


async def _gather(s: Session):
    docs = await s.api.list_documents()
    requests = await s.api.list_access_requests()
    consents = await s.api.list_consents()
    return docs, requests, consents


def _document_row(s: Session, d) -> ft.Control:
    """Title and details first, the origin badge underneath: stays readable on a phone."""
    t = s.t
    return ui.card(
        ft.Column(
            [
                ft.Row(
                    [
                        ft.Icon(ft.Icons.DESCRIPTION, color=C.TEAL, size=26),
                        ft.Column(
                            [
                                ui.text(d.title, size=14, weight=ft.FontWeight.W_600),
                                ui.text(
                                    f"{_doctype(t, d.doc_type)} · {d.size_bytes // 1024 or 1} KB · "
                                    + t("patient.added_on", when=ui.when(t, d.created_at)),
                                    size=12,
                                    color=C.MUTED,
                                ),
                            ],
                            spacing=2,
                            expand=True,
                        ),
                    ],
                    spacing=12,
                ),
                ui.source_badge(t, d.source),
            ],
            spacing=8,
        )
    )


def _summary_row(s: Session, icon: str, title: str, subtitle: str, target: str) -> ft.Control:
    return ui.card(
        ft.Row(
            [
                ft.Icon(icon, color=C.TEAL, size=22),
                ft.Column(
                    [ui.text(title, size=14, weight=ft.FontWeight.W_600), ui.text(subtitle, size=12, color=C.MUTED)],
                    spacing=2,
                    expand=True,
                ),
                ft.Icon(ft.Icons.CHEVRON_RIGHT, color=C.MUTED),
            ],
            spacing=12,
        ),
        on_click=lambda e: s.page.run_task(s.go, target),
    )


# --------------------------------------------------------------------------- inbox


def request_card(s: Session, r: AccessRequestView, *, actions: bool = True) -> ft.Control:
    t = s.t
    who = f"{r.requester.name} - {r.organisation.name}" if r.requester and r.organisation else t("patient.a_clinician")
    document_title = r.document.title if r.document else t("patient.one_document")
    body = [
        ft.Row(
            [ui.text(document_title, size=15, weight=ft.FontWeight.W_600), _request_badge(t, r.status)],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        ),
        ui.info_row(ft.Icons.PERSON, t("patient.who_is_asking"), who),
        ui.info_row(ft.Icons.FLAG, t("patient.purpose"), _purpose(t, r.purpose)),
        ui.info_row(ft.Icons.SCHEDULE, t("patient.access_until"), ui.when(t, r.requested_expiry)),
        ui.info_row(ft.Icons.DESCRIPTION, t("patient.origin"), ui.source_text(t, r.document)),
    ]
    if actions and r.status == "PENDING":
        approve = ui.primary_button(t("patient.approve"), None, icon=ft.Icons.CHECK)
        decline = ui.danger_button(t("patient.decline"), None, icon=ft.Icons.CLOSE)
        cancel = ft.TextButton(t("patient.cancel"), icon=ft.Icons.UNDO)

        async def decide(e, decision: str):
            label = t(
                {"APPROVE": "patient.approve", "DECLINE": "patient.decline", "CANCEL": "patient.cancel"}[decision]
            )
            purpose = _purpose(t, r.purpose)
            if s.lang == "en":
                purpose = purpose.lower()
            ok = await s.confirm(
                t(f"patient.ask.{decision}"),
                t(
                    "patient.decision_body",
                    who=who,
                    document=document_title,
                    purpose=purpose,
                    when=ui.when(t, r.requested_expiry),
                ),
                label,
                danger=decision != "APPROVE",
            )
            if not ok:
                return
            async with s.busy(approve, decline, cancel):
                try:
                    await s.api.decide(r.id, decision)
                except ApiError as err:
                    s.snack(s.error_message(err), "error")
                    await s.go(s.view_name, **s.params)
                    return
            if decision == "APPROVE":
                s.mark_step("approve")
                s.snack(t("patient.approved_snack"), "success")
            else:
                s.snack(
                    t(
                        "patient.declined_snack",
                        label=t("patient.declined_word" if decision == "DECLINE" else "patient.cancelled_word"),
                    ),
                    "info",
                )
            await s.go("patient_inbox")

        approve.on_click = lambda e: s.page.run_task(decide, e, Decision.APPROVE)
        decline.on_click = lambda e: s.page.run_task(decide, e, Decision.DECLINE)
        cancel.on_click = lambda e: s.page.run_task(decide, e, Decision.CANCEL)
        body.append(ui.button_row(approve, decline, cancel, sm=4))
    elif r.decision_note:
        body.append(ui.text(t("patient.your_note", note=r.decision_note), size=12, color=C.MUTED, italic=True))
    return ui.card(ft.Column(body, spacing=8))


async def inbox(s: Session, box: ft.Container) -> None:
    t = s.t
    requests = await s.api.list_access_requests()
    pending = [r for r in requests if r.status == "PENDING"]
    decided = [r for r in requests if r.status != "PENDING"]
    items: list[ft.Control] = (
        [ui.title(t("patient.waiting_count", n=len(pending)))]
        if pending
        else [ui.empty_state(ft.Icons.INBOX, t("patient.inbox_empty"), t("patient.inbox_empty_hint"))]
    )
    items += [request_card(s, r) for r in pending]
    if decided:
        items += [ui.divider(), ui.section(t("patient.decided_requests"))] + [
            request_card(s, r, actions=False) for r in decided
        ]
    if s.cfg.demo_mode and not requests:
        items.append(
            ui.card(ui.text(t("demo.inbox_hint"), size=13, color=C.TEAL), bgcolor=C.TEAL_LIGHT, border_color=None)
        )
    box.content = ft.Column(items, spacing=10, scroll=ft.ScrollMode.AUTO)
    s.page.update()


async def request_detail(s: Session, box: ft.Container) -> None:
    r = await s.api.get_access_request(s.params["id"])
    box.content = ft.Column(
        [ui.title(s.t("patient.request_title")), request_card(s, r)], spacing=10, scroll=ft.ScrollMode.AUTO
    )
    s.page.update()


# --------------------------------------------------------------------------- permissions / QR


async def consents(s: Session, box: ft.Container) -> None:
    t = s.t
    grants = await s.api.list_consents()
    if not grants:
        items: list[ft.Control] = [
            ui.empty_state(ft.Icons.QR_CODE, t("patient.permissions_empty"), t("patient.permissions_empty_hint"))
        ]
    else:
        items = [ui.title(t("patient.permissions_given"))]
        for g in grants:
            r = g.request
            who = f"{r.requester.name} - {r.organisation.name}" if r.requester and r.organisation else "-"
            document_title = r.document.title if r.document else t("common.document")
            row = [
                ft.Row(
                    [ui.text(document_title, size=15, weight=ft.FontWeight.W_600), _grant_badge(t, g)],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                ui.info_row(ft.Icons.PERSON, t("patient.who"), who),
                ui.info_row(ft.Icons.FLAG, t("patient.purpose"), _purpose(t, r.purpose)),
                ui.info_row(
                    ft.Icons.SCHEDULE,
                    t("patient.valid_until"),
                    ui.when(t, g.expires_at)
                    + (t("patient.revoked_on", when=ui.when(t, g.revoked_at)) if g.revoked_at else ""),
                ),
            ]
            buttons: list[ft.Control] = []
            if g.status == "ACTIVE" and g.expires_at > datetime.now(UTC):
                show = ui.primary_button(t("patient.show_code"), None, icon=ft.Icons.QR_CODE)
                show.on_click = lambda e, gid=g.id: s.page.run_task(s.go, "patient_qr", id=gid)
                revoke = ui.danger_button(t("patient.revoke"), None, icon=ft.Icons.BLOCK)

                async def do_revoke(e, grant=g, who=who, document_title=document_title, revoke=revoke):
                    ok = await s.confirm(
                        t("patient.revoke_title"),
                        t("patient.revoke_body", who=who, document=document_title),
                        t("patient.revoke"),
                        danger=True,
                    )
                    if not ok:
                        return
                    async with s.busy(revoke):
                        try:
                            await s.api.revoke_consent(grant.id)
                        except ApiError as err:
                            s.snack(s.error_message(err), "error")
                            return
                    s.mark_step("revoke")
                    s.snack(t("patient.revoked_snack"), "success")
                    await s.go("patient_consents")

                revoke.on_click = lambda e, handler=do_revoke: s.page.run_task(handler, e)
                buttons = [show, revoke]
            row.append(
                ui.button_row(*buttons, sm=6)
                if buttons
                else ui.text(t("patient.no_longer_allows"), size=12, color=C.MUTED, italic=True)
            )
            items.append(ui.card(ft.Column(row, spacing=8)))
    if s.cfg.demo_mode:
        items.append(
            ui.card(ui.text(t("patient.code_tip"), size=12, color=C.MUTED), bgcolor=C.PAPER, border_color=None)
        )
    box.content = ft.Column(items, spacing=10, scroll=ft.ScrollMode.AUTO)
    s.page.update()


async def show_qr(s: Session, box: ft.Container) -> None:
    t = s.t
    grant = next((g for g in await s.api.list_consents() if g.id == s.params["id"]), None)
    if grant is None:
        box.content = ui.error_state(t, t("patient.code_missing"), on_retry=lambda e: s.go("patient_consents"))
        s.page.update()
        return
    r = grant.request
    try:
        challenge = await s.api.create_challenge(grant.id)
    except ApiError as err:
        box.content = ui.error_state(t, s.error_message(err), on_retry=lambda e: s.go("patient_consents"))
        s.page.update()
        return
    s.mark_step("qr")

    import segno

    qr_src = segno.make(challenge.token, error="m").png_data_uri(scale=10, border=2)
    qr_size = s.content_width(260)
    countdown = ft.Text("", size=30, weight=ft.FontWeight.BOLD, color=C.TEAL)
    bar = ft.ProgressBar(value=1, color=C.TEAL, bgcolor=C.LINE)
    qr = ft.Image(src=qr_src, width=qr_size, height=qr_size)
    token_field = ui.field(t("patient.token_field"), value=challenge.token, multiline=True)
    copy = ui.secondary_button(t("patient.copy_token"), None, icon=ft.Icons.CONTENT_COPY)

    async def do_copy(e):
        await s.clipboard.set(challenge.token)
        s.snack(t("patient.copied_snack"), "info")

    copy.on_click = do_copy

    def remaining() -> float:
        return (challenge.expires_at - datetime.now(UTC)).total_seconds()

    async def tick():
        import asyncio

        while remaining() > 0:
            secs = int(remaining())
            countdown.value = f"{secs // 60}:{secs % 60:02d}"
            bar.value = max(0.0, min(1.0, remaining() / s.cfg.challenge_ttl_seconds))
            s.page.update()
            await asyncio.sleep(1)
        countdown.value = t("patient.code_expired")
        countdown.color = C.RED
        bar.value = 0
        qr.visible = False
        copy.disabled = True
        s.page.update()

    document_title = r.document.title if r.document else t("patient.one_document_lower")
    box.content = ft.Column(
        [
            ui.card(
                ft.Column(
                    [
                        ui.text(t("patient.show_this_code"), size=12, color=C.MUTED),
                        ui.text(
                            f"{r.requester.name} - {r.organisation.name}" if r.requester and r.organisation else "-",
                            size=15,
                            weight=ft.FontWeight.W_600,
                        ),
                        ui.text(
                            t("patient.for_document", document=document_title, purpose=_purpose(t, r.purpose)),
                            size=13,
                            color=C.MUTED,
                        ),
                    ],
                    spacing=2,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                bgcolor=C.TEAL_LIGHT,
                border_color=None,
            ),
            ft.Row([qr], alignment=ft.MainAxisAlignment.CENTER),
            ft.Row([countdown], alignment=ft.MainAxisAlignment.CENTER),
            ft.Container(content=bar, padding=ft.Padding(left=20, top=0, right=20, bottom=10)),
            ft.Row([copy], alignment=ft.MainAxisAlignment.CENTER),
            token_field,
            ui.card(
                ft.Row(
                    [
                        ft.Icon(ft.Icons.LOCK, color=C.TEAL, size=18),
                        ui.text(t("patient.code_note"), size=12, color=C.MUTED, expand=True),
                    ],
                    spacing=10,
                ),
                bgcolor=C.PAPER,
                border_color=None,
            ),
            ft.TextButton(
                t("patient.new_code"),
                icon=ft.Icons.REFRESH,
                on_click=lambda e: s.page.run_task(s.go, "patient_qr", id=grant.id),
            ),
        ],
        spacing=10,
        scroll=ft.ScrollMode.AUTO,
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
    )
    s.page.update()
    s.page.run_task(tick)


# --------------------------------------------------------------------------- activity


async def activity(s: Session, box: ft.Container) -> None:
    t = s.t
    events = await s.api.list_audit_events()
    s.mark_step("activity")
    items: list[ft.Control] = [
        ui.title(t("patient.events_count", n=len(events))),
        ui.text(t("patient.activity_note"), size=13, color=C.MUTED),
    ]
    items += [ui.timeline_item(t, e, viewer_is_patient=True) for e in events] or [
        ui.empty_state(ft.Icons.HISTORY, t("patient.nothing_recorded"))
    ]
    box.content = ft.Column(items, spacing=6, scroll=ft.ScrollMode.AUTO)
    s.page.update()
