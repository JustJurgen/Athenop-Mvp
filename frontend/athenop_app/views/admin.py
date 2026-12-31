"""Clinic admin: the clinic's own audit trail (never another clinic's)."""

from __future__ import annotations

import flet as ft

from .. import components as ui
from .. import config as C
from ..state import Session


async def events(s: Session, box: ft.Container) -> None:
    s.page_title.value = "Clinic events"
    events = await s.api.list_audit_events()
    denied = [e for e in events if e.outcome == "DENIED"]
    verified = [e for e in events if e.event_type == "VERIFICATION_VERIFIED"]
    items = [
        ft.Row(
            [
                ui.status_badge("info", f"{len(events)} events"),
                ui.status_badge("verified", f"{len(verified)} checks passed"),
                ui.status_badge("denied", f"{len(denied)} refused"),
            ],
            spacing=8,
            wrap=True,
        ),
        ui.card(
            ft.Row(
                [
                    ft.Icon(ft.Icons.SHIELD, color=C.TEAL),
                    ui.text(
                        "This log is append-only: no screen, no API and no administrator can edit or delete an event. A privacy officer can rebuild who asked, what was decided and which check passed or failed.",
                        size=13,
                    ),
                ],
                spacing=10,
            ),
            bgcolor=C.TEAL_LIGHT,
            border_color=None,
        ),
    ]
    items += [ui.timeline_item(e, viewer_is_patient=False) for e in events] or [
        ui.empty_state(ft.Icons.HISTORY, "No events yet for this clinic")
    ]
    box.content = ft.Column(items, spacing=6, scroll=ft.ScrollMode.AUTO)
    s.page.update()
