"""Clinic admin: the clinic's own audit trail (never another clinic's) and the hash chain over it."""

from __future__ import annotations

import flet as ft
from athenop_shared.rules import ApiError

from .. import components as ui
from .. import config as C
from ..state import Session


async def events(s: Session, box: ft.Container) -> None:
    t = s.t
    try:
        s.params["chain"] = await s.api.audit_chain()  # the server recomputes every hash on this request
    except ApiError:
        s.params["chain"] = None  # the list below still shows every event
    events = await s.api.list_audit_events()
    denied = [e for e in events if e.outcome == "DENIED"]
    verified = [e for e in events if e.event_type == "VERIFICATION_VERIFIED"]
    items: list[ft.Control] = [_chain_card(s)]
    items.append(
        ft.Row(
            [
                ui.status_badge("info", t("admin.events_count", n=len(events))),
                ui.status_badge("verified", t("admin.passed_count", n=len(verified))),
                ui.status_badge("denied", t("admin.refused_count", n=len(denied))),
            ],
            spacing=8,
            wrap=True,
        )
    )
    items.append(
        ui.card(
            ft.Row(
                [ft.Icon(ft.Icons.SHIELD, color=C.TEAL), ui.text(t("admin.append_only_note"), size=13, expand=True)],
                spacing=10,
            ),
            bgcolor=C.TEAL_LIGHT,
            border_color=None,
        ),
    )
    items += [ui.timeline_item(t, e, viewer_is_patient=False) for e in events] or [
        ui.empty_state(ft.Icons.HISTORY, t("admin.no_events"))
    ]
    box.content = ft.Column(items, spacing=6, scroll=ft.ScrollMode.AUTO)
    s.page.update()


def _chain_card(s: Session) -> ft.Control:
    """The chain was recomputed by the server on this request: intact or broken, in so many words."""
    t = s.t
    report = s.params.get("chain")
    if report is None:
        return ft.Container()  # the report could not be fetched: the list below still shows every event
    if report.ok:
        title, color, icon = t("admin.chain_ok"), C.TEAL, ft.Icons.LINK
        detail = t("admin.chain_detail", events=report.events, own=report.own_events, head=report.head[:16] + "…")
    else:
        title, color, icon = t("admin.chain_broken"), C.RED, ft.Icons.LINK_OFF
        detail = t("admin.chain_broken_detail", seq=report.broken_at or 0)
    return ui.card(
        ft.Column(
            [
                ft.Row([ft.Icon(icon, color=color), ui.text(title, size=15, weight=ft.FontWeight.W_700)], spacing=8),
                ui.text(detail, size=13),
                ui.text(t("admin.chain_note"), size=11, color=C.MUTED),
                ui.button_row(
                    ui.secondary_button(
                        t("admin.chain_verify"), lambda e: s.page.run_task(_verify, s), icon=ft.Icons.REFRESH
                    ),
                    ui.secondary_button(
                        t("admin.chain_export"), lambda e: s.page.run_task(_export, s), icon=ft.Icons.DOWNLOAD
                    ),
                    sm=6,
                ),
            ],
            spacing=6,
            tight=True,
        ),
        bgcolor=C.TEAL_LIGHT if report.ok else "#FDECEA",
        border_color=None,
    )


async def _verify(s: Session) -> None:
    await events(s, s.content)


async def _export(s: Session) -> None:
    try:
        data, headers = await s.api.audit_chain_export()
    except ApiError as err:
        s.snack(s.error_message(err), "error")
        return
    name = next(
        (v.split("filename=")[1].strip('"') for k, v in headers.items() if k.lower() == "content-disposition"), ""
    )
    s.file_picker.save_file(
        dialog_title=s.t("admin.chain_export"), file_name=name or "athenop-audit-chain.json", src_bytes=data
    )
    s.snack(s.t("admin.chain_exported"), "info")
