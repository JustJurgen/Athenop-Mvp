"""Reusable widgets and theming. Every colour-coded state also has words and an icon (WCAG).

Widgets that show a fixed text take `t`, the session's translation function (`s.t`).
"""

from __future__ import annotations

import dataclasses
from datetime import datetime

import flet as ft

from . import config as C
from .i18n import S


@dataclasses.dataclass
class SafeNavigationBar(ft.NavigationBar):
    """A navigation bar that never crashes on a tab index the bar no longer has.

    The browser reports the selected tab back to the server. After a role switch the bar can
    have fewer tabs than the index the browser still holds (a real session log showed
    "selected_index (4) is out of range" on every later screen update). An impossible index now
    falls back to `preferred_index` (the tab of the view on screen), else the first tab.
    """

    def before_update(self):
        count = len([d for d in self.destinations or [] if d.visible])
        if count >= 2 and not (0 <= self.selected_index < count):
            preferred = getattr(self, "preferred_index", 0)
            self.selected_index = preferred if 0 <= preferred < count else 0
        super().before_update()


def make_theme(dark: bool = False) -> ft.Theme:
    light = not dark
    scheme = ft.ColorScheme(
        primary=C.NAVY if light else C.MINT,
        on_primary=C.WHITE if light else C.NAVY,
        primary_container=C.TEAL_LIGHT if light else C.NAVY_SOFT,
        on_primary_container=C.NAVY if light else C.SOFT_MINT,
        secondary=C.TEAL if light else C.MINT,
        surface=C.WHITE if light else "#152A3D",
        on_surface=C.INK if light else "#E6EEF5",
        on_surface_variant=C.MUTED if light else "#A9BCCD",
        surface_container_low=C.PAPER if light else "#122538",
        outline=C.LINE if light else "#2F4A62",
        error=C.RED if light else "#FFB4AB",
    )
    roomy = ft.ButtonStyle(padding=ft.Padding(left=20, top=14, right=20, bottom=14))  # comfortable to tap
    return ft.Theme(
        color_scheme=scheme,
        use_material3=True,
        font_family="Inter",  # the website's typeface; registered in Session.boot()
        scaffold_bgcolor=C.PAPER if light else C.NAVY_DEEP,
        button_theme=ft.ButtonTheme(style=roomy),
        filled_button_theme=ft.FilledButtonTheme(style=roomy),
        text_button_theme=ft.TextButtonTheme(style=roomy),
    )


def outline(width, color) -> ft.Border:
    """Uniform border (Flet 1.x has no border.all helper)."""
    side = ft.BorderSide(width, color)
    return ft.Border(left=side, top=side, right=side, bottom=side)


def button_row(*buttons: ft.Control, sm: int = 4) -> ft.ResponsiveRow:
    """Buttons side by side on wide screens (sm columns each), stacked on phones."""
    for b in buttons:
        b.col = {"xs": 12, "sm": sm}
    return ft.ResponsiveRow(list(buttons), spacing=8, run_spacing=8)


def full_width(control: ft.Control) -> ft.Row:
    """Cards shrink-wrap by default; this makes a card span the available width, so its text wraps.

    A Row gives a child without `expand` no maximum width (Flutter lays it out unbounded), so the card would
    grow as wide as its longest line and run off a phone screen.
    """
    control.expand = True
    return ft.Row([control], expand=True)


def text(
    value: str, size: float = 14, color: str | None = None, weight: str | None = None, italic: bool = False, **kw
) -> ft.Text:
    return ft.Text(value, size=size, color=color or C.INK, weight=weight or ft.FontWeight.NORMAL, italic=italic, **kw)


def title(value: str) -> ft.Text:
    return ft.Text(value, size=22, weight=ft.FontWeight.BOLD, color=C.INK)


def subtitle(value: str) -> ft.Text:
    return ft.Text(value, size=13, color=C.MUTED)


def section(value: str) -> ft.Text:
    return ft.Text(value, size=12, weight=ft.FontWeight.W_600, color=C.MUTED)


def card(
    content,
    *,
    bgcolor: str = C.WHITE,
    padding: float = 16,
    radius: float = 16,
    border_color: str | None = C.LINE,
    on_click=None,
    width=None,
) -> ft.Container:
    return ft.Container(
        content=content,
        bgcolor=bgcolor,
        padding=padding,
        border_radius=radius,
        border=outline(1, border_color) if border_color else None,
        on_click=on_click,
        width=width,
    )


def info_row(icon: str, label: str, value: str, value_color: str | None = None) -> ft.Row:
    return ft.Row(
        [
            ft.Icon(icon, color=C.TEAL, size=20),
            ft.Column(
                [
                    text(label, size=11, color=C.MUTED),
                    text(value, size=14, color=value_color or C.INK, weight=ft.FontWeight.W_500),
                ],
                spacing=1,
                expand=True,
            ),
        ],
        spacing=12,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )


def status_badge(kind: str, label: str) -> ft.Container:
    """kind: verified / denied / unknown / pending / active / revoked / expired / info / orange."""
    palette = {
        "verified": (C.GREEN, C.GREEN_LIGHT, ft.Icons.CHECK_CIRCLE),
        "active": (C.GREEN, C.GREEN_LIGHT, ft.Icons.CHECK_CIRCLE),
        "denied": (C.RED, C.RED_LIGHT, ft.Icons.CANCEL),
        "revoked": (C.RED, C.RED_LIGHT, ft.Icons.CANCEL),
        "expired": (C.RED, C.RED_LIGHT, ft.Icons.SCHEDULE),
        "unknown": (C.AMBER, C.AMBER_LIGHT, ft.Icons.HELP),
        "pending": (C.AMBER, C.AMBER_LIGHT, ft.Icons.SCHEDULE),
        "info": (C.TEAL, C.TEAL_LIGHT, ft.Icons.INFO),
        "orange": (C.ORANGE, C.ORANGE_LIGHT, ft.Icons.PERSON),
    }
    fg, bg, icon = palette.get(kind, palette["info"])
    return ft.Container(
        content=ft.Row(
            [ft.Icon(icon, color=fg, size=16), ft.Text(label, size=12, weight=ft.FontWeight.W_600, color=fg)],
            spacing=6,
            tight=True,
        ),
        bgcolor=bg,
        padding=ft.Padding(left=10, top=5, right=12, bottom=5),
        border_radius=20,
    )


def source_badge(t, source: str) -> ft.Container:
    """Origin is always shown in words, never by colour alone (T25)."""
    if source == "PROVIDER_ISSUED":
        return status_badge("verified", t("source.PROVIDER_ISSUED"))
    return status_badge("orange", t("source.PATIENT_UPLOADED"))


def source_text(t, document) -> str:
    """The origin of a document in the visitor's language (the server label is English-only)."""
    key = f"source.{getattr(document, 'source', None)}"
    return t(key) if key in S else (getattr(document, "source_label", "") or "-")


def demo_banner(t) -> ft.Container:
    return ft.Container(
        content=ft.Row(
            [
                ft.Icon(ft.Icons.SCIENCE, color=C.NAVY, size=18),
                ft.Text(
                    t("demo.banner"), size=12, weight=ft.FontWeight.W_700, color=C.NAVY, expand=True, no_wrap=False
                ),
            ],
            spacing=8,
        ),
        bgcolor=C.AMBER_LIGHT,
        padding=ft.Padding(left=14, top=8, right=14, bottom=8),
        border_radius=0,
    )


def empty_state(icon: str, message: str, hint: str | None = None) -> ft.Container:
    return ft.Container(
        content=ft.Column(
            [ft.Icon(icon, size=44, color=C.MUTED), text(message, size=15, weight=ft.FontWeight.W_500, color=C.MUTED)]
            + ([text(hint, size=12, color=C.MUTED, italic=True)] if hint else []),
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=6,
        ),
        alignment=ft.Alignment.CENTER,
        padding=32,
    )


def error_state(t, message: str, on_retry=None) -> ft.Container:
    return card(
        ft.Column(
            [
                ft.Row(
                    [
                        ft.Icon(ft.Icons.ERROR, color=C.RED, size=22),
                        text(t("common.error_title"), size=15, weight=ft.FontWeight.W_600),
                    ],
                    spacing=8,
                ),
                text(message, size=13, color=C.MUTED),
                ft.TextButton(t("common.try_again"), icon=ft.Icons.REFRESH, on_click=on_retry)
                if on_retry
                else ft.Container(),
            ],
            spacing=6,
        ),
        bgcolor=C.RED_LIGHT,
        border_color=None,
    )


def loading(t, message: str | None = None) -> ft.Control:
    return ft.Column(
        [ft.ProgressBar(), text(message or t("common.loading"), size=13, color=C.MUTED)],
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        spacing=10,
    )


def primary_button(
    label: str, on_click, *, icon: str | None = None, color: str = C.NAVY, disabled: bool = False, expand: bool = False
) -> ft.Button:
    return ft.Button(
        label, icon=icon, on_click=on_click, bgcolor=color, color=C.WHITE, disabled=disabled, expand=expand
    )


def secondary_button(label: str, on_click, *, icon: str | None = None) -> ft.Button:
    """A quieter button on white: pale mint background, deep teal text."""
    return ft.Button(label, icon=icon, on_click=on_click, bgcolor=C.SOFT_MINT, color=C.NAVY)


def danger_button(label: str, on_click, *, icon: str | None = None) -> ft.Button:
    return ft.Button(label, icon=icon, on_click=on_click, bgcolor=C.RED_LIGHT, color=C.RED)


def result_banner(result: str, heading: str, body: str) -> ft.Container:
    kind = {"VERIFIED": "verified", "DENIED": "denied"}.get(result, "unknown")
    fg, bg, icon = {
        "verified": (C.GREEN, C.GREEN_LIGHT, ft.Icons.VERIFIED_USER),
        "denied": (C.RED, C.RED_LIGHT, ft.Icons.GPP_BAD),
    }.get(kind, (C.AMBER, C.AMBER_LIGHT, ft.Icons.HELP))
    return ft.Container(
        content=ft.Column(
            [
                ft.Row(
                    [ft.Icon(icon, color=fg, size=30), ft.Text(heading, size=20, weight=ft.FontWeight.BOLD, color=fg)],
                    spacing=10,
                ),
                ft.Text(body, size=14, color=C.INK),
            ],
            spacing=6,
        ),
        bgcolor=bg,
        padding=20,
        border_radius=16,
    )


def when(t, dt: datetime | None) -> str:
    """A date and time in the session's language."""
    if not dt:
        return "-"
    local = dt.astimezone()
    month = t(
        "month." + ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][local.month - 1]
    )
    return f"{local.day} {month} {local.year}, {local.hour:02d}:{local.minute:02d}"


def timeline_item(t, event, viewer_is_patient: bool) -> ft.Container:
    event_key = f"event.{event.event_type}"
    label = t(event_key) if event_key in S else event.event_type.replace("_", " ").title()
    kind = "verified" if event.outcome == "SUCCESS" else ("denied" if event.outcome == "DENIED" else "unknown")
    icon = {"SUCCESS": ft.Icons.CHECK_CIRCLE, "DENIED": ft.Icons.CANCEL}.get(event.outcome, ft.Icons.HELP)
    fg = {"SUCCESS": C.GREEN, "DENIED": C.RED}.get(event.outcome, C.AMBER)
    reason_key = f"reason.{event.reason}"
    reason = t(reason_key) if event.reason and reason_key in S else ""
    actor = t("common.you") if viewer_is_patient and event.actor == "You" else event.actor
    target = event.target or ""
    caption = f"{actor} · {target}" if target else actor
    return ft.Container(
        content=ft.Row(
            [
                ft.Container(
                    content=ft.Icon(icon, color=fg, size=18),
                    bgcolor=C.PAPER,
                    width=36,
                    height=36,
                    border_radius=18,
                    alignment=ft.Alignment.CENTER,
                ),
                ft.Column(
                    [
                        ft.Row(
                            [
                                ft.Text(label, size=14, weight=ft.FontWeight.W_600, color=C.INK, expand=True),
                                status_badge(kind, t(f"status.{event.outcome}")),
                            ],
                            spacing=8,
                        ),
                        text(caption, size=12, color=C.MUTED),
                        text(reason, size=12, color=C.MUTED, italic=True) if reason else ft.Container(height=0),
                    ],
                    spacing=2,
                    expand=True,
                ),
            ],
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.START,
        ),
        padding=ft.Padding(left=4, top=8, right=4, bottom=8),
    )


def field(
    label: str,
    *,
    value: str = "",
    password: bool = False,
    multiline: bool = False,
    hint: str | None = None,
    on_change=None,
    on_submit=None,
    keyboard_type=None,
    autofocus: bool = False,
) -> ft.TextField:
    return ft.TextField(
        label=label,
        value=value,
        password=password,
        can_reveal_password=password,
        multiline=multiline,
        min_lines=3 if multiline else None,
        hint_text=hint,
        on_change=on_change,
        on_submit=on_submit,
        keyboard_type=keyboard_type,
        autofocus=autofocus,
        border=ft.OutlineInputBorder(),
        filled=True,
        bgcolor=C.WHITE,
    )


def divider() -> ft.Control:
    return ft.Divider(color=C.LINE, height=1)
