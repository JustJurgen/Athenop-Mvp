"""Patient screens: home, inbox, request decision, permissions (QR), activity."""

from __future__ import annotations

from datetime import UTC, datetime

import flet as ft
from athenop_shared.enums import Decision
from athenop_shared.models import AccessRequestView, ConsentGrantView
from athenop_shared.rules import ApiError

from .. import components as ui
from .. import config as C
from ..state import Session


def _when(dt: datetime | None) -> str:
    return dt.astimezone().strftime("%d %b %Y, %H:%M") if dt else "-"


def _purpose(code: str) -> str:
    return C.PURPOSE_LABELS.get(code, code.replace("_", " ").title())


def _grant_badge(g: ConsentGrantView) -> ft.Control:
    now = datetime.now(UTC)
    if g.status == "REVOKED":
        return ui.status_badge("revoked", "Revoked")
    if g.expires_at <= now:
        return ui.status_badge("expired", "Expired")
    return ui.status_badge("active", "Active")


def _guide(s: Session) -> ft.Control:
    """Demo script progress. Shown only in demo mode; harmless in real use (hidden)."""
    if not s.cfg.demo_mode:
        return ft.Container(height=0)
    rows = []
    from ..state import DEMO_STEPS

    for _i, (key, label) in enumerate(DEMO_STEPS, start=1):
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
                        label,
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
                ui.section("DEMO SCRIPT - 5 MINUTES"),
                *rows,
                ui.text(f"Next: {s.step_hint()}", size=12, color=C.TEAL, weight=ft.FontWeight.W_600),
            ],
            spacing=4,
        ),
        bgcolor=C.TEAL_LIGHT,
        border_color=None,
    )


# --------------------------------------------------------------------------- home


async def home(s: Session, box: ft.Container) -> None:
    s.page_title.value = f"{C.PRODUCT_NAME} - {s.me.full_name}"
    docs, requests, consents = await _gather(s)
    pending = [r for r in requests if r.status == "PENDING"]
    active = [g for g in consents if g.status == "ACTIVE" and g.expires_at > datetime.now(UTC)]

    items = [
        ft.Row(
            [ui.title("My health documents"), ui.status_badge("info", f"{len(docs)} documents")],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        ),
        *([_document_row(d) for d in docs] or [ui.empty_state(ft.Icons.FOLDER, "No documents yet")]),
        ui.divider(),
        ft.Row(
            [
                ui.title("Sharing"),
                ui.status_badge("pending", f"{len(pending)} open requests")
                if pending
                else ui.status_badge("info", "No open requests"),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        ),
        _summary_row(s, ft.Icons.INBOX, "Open requests", f"{len(pending)} waiting for your decision", "patient_inbox"),
        _summary_row(
            s,
            ft.Icons.QR_CODE,
            "Active permissions",
            f"{len(active)} permission(s) can show a verification code",
            "patient_consents",
        ),
        _summary_row(s, ft.Icons.HISTORY, "Activity", "Every request, decision, check and revocation", "patient_activity"),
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


def _document_row(d) -> ft.Control:
    return ui.card(
        ft.Row(
            [
                ft.Icon(ft.Icons.DESCRIPTION, color=C.TEAL, size=26),
                ft.Column(
                    [
                        ui.text(d.title, size=14, weight=ft.FontWeight.W_600),
                        ui.text(
                            f"{C.DOC_TYPE_LABELS.get(d.doc_type, d.doc_type)} · {d.size_bytes // 1024 or 1} KB · added {_when(d.created_at)}",
                            size=12,
                            color=C.MUTED,
                        ),
                    ],
                    spacing=2,
                    expand=True,
                ),
                ui.source_badge(d.source),
            ],
            spacing=12,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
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
    who = f"{r.requester.name} - {r.organisation.name}" if r.requester and r.organisation else "A clinician"
    body = [
        ft.Row(
            [
                ui.text(r.document.title if r.document else "One document", size=15, weight=ft.FontWeight.W_600),
                ui.status_badge(r.status.lower() if r.status != "APPROVED" else "active", r.status.title()),
            ],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        ),
        ui.info_row(ft.Icons.PERSON, "WHO IS ASKING", who),
        ui.info_row(ft.Icons.FLAG, "PURPOSE", _purpose(r.purpose)),
        ui.info_row(ft.Icons.SCHEDULE, "ACCESS UNTIL", _when(r.requested_expiry)),
        ui.info_row(ft.Icons.DESCRIPTION, "ORIGIN", r.document.source_label if r.document else "-"),
    ]
    if actions and r.status == "PENDING":
        approve = ui.primary_button("Approve", None, icon=ft.Icons.CHECK)
        decline = ft.Button("Decline", icon=ft.Icons.CLOSE, bgcolor=C.RED_LIGHT, color=C.RED)
        cancel = ft.TextButton("Cancel", icon=ft.Icons.UNDO)

        async def decide(e, decision: str):
            label = {"APPROVE": "Approve", "DECLINE": "Decline", "CANCEL": "Cancel"}[decision]
            ok = await s.confirm(
                f"{label} this request?",
                f"{who} asks to see '{r.document.title if r.document else 'the document'}' for {_purpose(r.purpose).lower()} until {_when(r.requested_expiry)}.",
                label,
                danger=decision != "APPROVE",
            )
            if not ok:
                return
            async with s.busy(approve, decline, cancel):
                try:
                    await s.api.decide(r.id, decision)
                except ApiError as err:
                    s.snack(err.user_message, "error")
                    await s.go(s.view_name, **s.params)
                    return
            if decision == "APPROVE":
                s.mark_step("approve")
                s.snack("Access approved. A permission was created with exactly this scope.", "success")
            else:
                s.snack(f"Request {label.lower()}d. Nothing was shared.", "info")
            await s.go("patient_inbox")

        approve.on_click = lambda e: s.page.run_task(decide, e, Decision.APPROVE)
        decline.on_click = lambda e: s.page.run_task(decide, e, Decision.DECLINE)
        cancel.on_click = lambda e: s.page.run_task(decide, e, Decision.CANCEL)
        body.append(ui.button_row(approve, decline, cancel, sm=4))
    elif r.decision_note:
        body.append(ui.text(f"Your note: {r.decision_note}", size=12, color=C.MUTED, italic=True))
    return ui.card(ft.Column(body, spacing=8))


async def inbox(s: Session, box: ft.Container) -> None:
    s.page_title.value = "Requests to access my documents"
    requests = await s.api.list_access_requests()
    pending = [r for r in requests if r.status == "PENDING"]
    decided = [r for r in requests if r.status != "PENDING"]
    items = (
        [ui.title(f"{len(pending)} waiting for you")]
        if pending
        else [ui.empty_state(ft.Icons.INBOX, "No open requests", "When a clinician asks for one document, it appears here.")]
    )
    items += [request_card(s, r) for r in pending]
    if decided:
        items += [ui.divider(), ui.section("DECIDED REQUESTS")] + [request_card(s, r, actions=False) for r in decided]
    if s.cfg.demo_mode and not requests:
        items.append(
            ui.card(
                ui.text(
                    "Demo: no request yet. Use 'Switch role' to continue as the clinician and request the medication list.",
                    size=13,
                    color=C.TEAL,
                ),
                bgcolor=C.TEAL_LIGHT,
                border_color=None,
            )
        )
    box.content = ft.Column(items, spacing=10, scroll=ft.ScrollMode.AUTO)
    s.page.update()


async def request_detail(s: Session, box: ft.Container) -> None:
    r = await s.api.get_access_request(s.params["id"])
    s.page_title.value = "Request"
    box.content = ft.Column([request_card(s, r)], spacing=10, scroll=ft.ScrollMode.AUTO)
    s.page.update()


# --------------------------------------------------------------------------- permissions / QR


async def consents(s: Session, box: ft.Container) -> None:
    s.page_title.value = "Permissions"
    grants = await s.api.list_consents()
    if not grants:
        items = [
            ui.empty_state(
                ft.Icons.QR_CODE,
                "No permissions yet",
                "Approve a request to create one. A permission covers exactly one document, one clinician and one period.",
            )
        ]
    else:
        items = [ui.title("Permissions I have given")]
        for g in grants:
            r = g.request
            who = f"{r.requester.name} - {r.organisation.name}" if r.requester and r.organisation else "-"
            row = [
                ft.Row(
                    [
                        ui.text(r.document.title if r.document else "Document", size=15, weight=ft.FontWeight.W_600),
                        _grant_badge(g),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                ui.info_row(ft.Icons.PERSON, "WHO", who),
                ui.info_row(ft.Icons.FLAG, "PURPOSE", _purpose(r.purpose)),
                ui.info_row(
                    ft.Icons.SCHEDULE,
                    "VALID UNTIL",
                    _when(g.expires_at) + (f" (revoked {_when(g.revoked_at)})" if g.revoked_at else ""),
                ),
            ]
            buttons: list[ft.Control] = []
            if g.status == "ACTIVE" and g.expires_at > datetime.now(UTC):
                show = ui.primary_button("Show verification code", None, icon=ft.Icons.QR_CODE)
                show.on_click = lambda e, gid=g.id: s.page.run_task(s.go, "patient_qr", id=gid)
                revoke = ft.Button("Revoke", icon=ft.Icons.BLOCK, bgcolor=C.RED_LIGHT, color=C.RED)

                async def do_revoke(e, grant=g, who=who, r=r, revoke=revoke):
                    ok = await s.confirm(
                        "Revoke this permission?",
                        f"{who} will not be able to verify or open '{r.document.title if r.document else 'the document'}' from now on. This takes effect immediately.",
                        "Revoke",
                        danger=True,
                    )
                    if not ok:
                        return
                    async with s.busy(revoke):
                        try:
                            await s.api.revoke_consent(grant.id)
                        except ApiError as err:
                            s.snack(err.user_message, "error")
                            return
                    s.mark_step("revoke")
                    s.snack("Permission revoked. The next verification will be denied.", "success")
                    await s.go("patient_consents")

                revoke.on_click = lambda e: s.page.run_task(do_revoke, e)
                buttons = [show, revoke]
            row.append(
                ui.button_row(*buttons, sm=6)
                if buttons
                else ui.text("This permission no longer allows access.", size=12, color=C.MUTED, italic=True)
            )
            items.append(ui.card(ft.Column(row, spacing=8)))
    if s.cfg.demo_mode:
        items.append(
            ui.card(
                ui.text(
                    "Tip: a verification code works once, for 5 minutes, and contains no patient data - only a random token.",
                    size=12,
                    color=C.MUTED,
                ),
                bgcolor=C.PAPER,
                border_color=None,
            )
        )
    box.content = ft.Column(items, spacing=10, scroll=ft.ScrollMode.AUTO)
    s.page.update()


async def show_qr(s: Session, box: ft.Container) -> None:
    s.page_title.value = "Verification code"
    grant = next((g for g in await s.api.list_consents() if g.id == s.params["id"]), None)
    if grant is None:
        box.content = ui.error_state("This permission no longer exists.", on_retry=lambda e: s.go("patient_consents"))
        s.page.update()
        return
    r = grant.request
    try:
        challenge = await s.api.create_challenge(grant.id)
    except ApiError as err:
        box.content = ui.error_state(err.user_message, on_retry=lambda e: s.go("patient_consents"))
        s.page.update()
        return
    s.mark_step("qr")

    import segno

    qr_src = segno.make(challenge.token, error="m").png_data_uri(scale=10, border=2)
    countdown = ft.Text("", size=30, weight=ft.FontWeight.BOLD, color=C.TEAL)
    bar = ft.ProgressBar(value=1, color=C.TEAL, bgcolor=C.LINE)
    qr = ft.Image(src=qr_src, width=260, height=260)
    token_field = ui.field("Verification token (what the QR contains)", value=challenge.token, multiline=True)
    copy = ft.Button("Copy token", icon=ft.Icons.CONTENT_COPY, bgcolor=C.TEAL_LIGHT, color=C.TEAL)

    async def do_copy(e):
        s.clipboard.set(challenge.token)
        s.snack("Token copied. Paste it on the clinician's Verify screen.", "info")

    copy.on_click = do_copy

    def remaining() -> float:
        return (challenge.expires_at - datetime.now(UTC)).total_seconds()

    async def tick():
        while remaining() > 0:
            secs = int(remaining())
            countdown.value = f"{secs // 60}:{secs % 60:02d}"
            bar.value = max(0.0, min(1.0, remaining() / s.cfg.challenge_ttl_seconds))
            s.page.update()
            await _sleep(1)
        countdown.value = "Expired"
        countdown.color = C.RED
        bar.value = 0
        qr.visible = False
        copy.disabled = True
        s.page.update()

    box.content = ft.Column(
        [
            ui.card(
                ft.Column(
                    [
                        ui.text("Show this code to", size=12, color=C.MUTED),
                        ui.text(
                            f"{r.requester.name} - {r.organisation.name}" if r.requester and r.organisation else "-",
                            size=15,
                            weight=ft.FontWeight.W_600,
                        ),
                        ui.text(
                            f"For: {r.document.title if r.document else 'one document'} ({_purpose(r.purpose)})",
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
                        ui.text(
                            "The code contains only a random token. It reveals nothing about you, works once, and expires in 5 minutes. Only the clinic and clinician named above can use it.",
                            size=12,
                            color=C.MUTED,
                        ),
                    ],
                    spacing=10,
                ),
                bgcolor=C.PAPER,
                border_color=None,
            ),
            ft.TextButton(
                "Create a new code", icon=ft.Icons.REFRESH, on_click=lambda e: s.page.run_task(s.go, "patient_qr", id=grant.id)
            ),
        ],
        spacing=10,
        scroll=ft.ScrollMode.AUTO,
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
    )
    s.page.update()
    s.page.run_task(tick)


async def _sleep(seconds: float) -> None:
    import asyncio

    await asyncio.sleep(seconds)


# --------------------------------------------------------------------------- activity


async def activity(s: Session, box: ft.Container) -> None:
    s.page_title.value = "My activity"
    events = await s.api.list_audit_events()
    s.mark_step("activity")
    items = [
        ui.title(f"{len(events)} event(s)"),
        ui.text(
            "Who asked, what you decided, every check and its outcome. This list cannot be edited - not even by us.",
            size=13,
            color=C.MUTED,
        ),
    ]
    items += [ui.timeline_item(e, viewer_is_patient=True) for e in events] or [
        ui.empty_state(ft.Icons.HISTORY, "Nothing recorded yet")
    ]
    box.content = ft.Column(items, spacing=6, scroll=ft.ScrollMode.AUTO)
    s.page.update()
