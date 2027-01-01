"""Clinic admin: the clinic's own audit trail (never another clinic's)."""

from __future__ import annotations

import flet as ft

from .. import components as ui
from .. import config as C
from ..state import Session


async def events(s: Session, box: ft.Container) -> None:
    t = s.t
    events = await s.api.list_audit_events()
    denied = [e for e in events if e.outcome == "DENIED"]
    verified = [e for e in events if e.event_type == "VERIFICATION_VERIFIED"]
    items: list[ft.Control] = [
        ft.Row(
            [
                ui.status_badge("info", t("admin.events_count", n=len(events))),
                ui.status_badge("verified", t("admin.passed_count", n=len(verified))),
                ui.status_badge("denied", t("admin.refused_count", n=len(denied))),
            ],
            spacing=8,
            wrap=True,
        ),
        ui.card(
            ft.Row(
                [ft.Icon(ft.Icons.SHIELD, color=C.TEAL), ui.text(t("admin.append_only_note"), size=13, expand=True)],
                spacing=10,
            ),
            bgcolor=C.TEAL_LIGHT,
            border_color=None,
        ),
    ]
    items += [ui.timeline_item(t, e, viewer_is_patient=False) for e in events] or [
        ui.empty_state(ft.Icons.HISTORY, t("admin.no_events"))
    ]
    box.content = ft.Column(items, spacing=6, scroll=ft.ScrollMode.AUTO)
    s.page.update()
