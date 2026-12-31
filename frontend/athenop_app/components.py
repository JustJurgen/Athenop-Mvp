"""Reusable widgets and theming. Every colour-coded state also has words and an icon (WCAG)."""

from __future__ import annotations

import flet as ft

from . import config as C


def make_theme(dark: bool = False) -> ft.Theme:
    light = not dark
    scheme = ft.ColorScheme(
        primary=C.TEAL if light else "#7FD1C6",
        on_primary=C.WHITE if light else C.NAVY,
        primary_container=C.TEAL_LIGHT if light else "#0F4A46",
        on_primary_container=C.TEAL_DARK if light else "#D6F0EC",
        secondary=C.AMBER if light else "#E7B96A",
        surface=C.WHITE if light else "#152A33",
        on_surface=C.INK if light else "#E6EEEF",
        on_surface_variant=C.MUTED if light else "#A9BCC3",
        surface_container_low=C.PAPER if light else "#12262E",
        outline=C.LINE if light else "#2F4651",
        error=C.RED if light else "#FFB4AB",
    )
    return ft.Theme(color_scheme=scheme, use_material3=True, scaffold_bgcolor=C.PAPER if light else "#0E2229")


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
    """Cards shrink-wrap by default; this makes a card span the available width."""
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
    radius: float = 14,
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
            ),
        ],
        spacing=12,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )


def status_badge(kind: str, label: str | None = None) -> ft.Container:
    """kind: verified / denied / unknown / pending / active / revoked / expired / info."""
    palette = {
        "verified": (C.GREEN, C.GREEN_LIGHT, ft.Icons.CHECK_CIRCLE),
        "active": (C.GREEN, C.GREEN_LIGHT, ft.Icons.CHECK_CIRCLE),
        "denied": (C.RED, C.RED_LIGHT, ft.Icons.CANCEL),
        "revoked": (C.RED, C.RED_LIGHT, ft.Icons.CANCEL),
        "expired": (C.RED, C.RED_LIGHT, ft.Icons.SCHEDULE),
        "unknown": (C.AMBER, C.AMBER_LIGHT, ft.Icons.HELP),
        "pending": (C.AMBER, C.AMBER_LIGHT, ft.Icons.SCHEDULE),
        "info": (C.TEAL, C.TEAL_LIGHT, ft.Icons.INFO),
        "orange": (C.ORANGE, "#FFF0DD", ft.Icons.PERSON),
    }
    fg, bg, icon = palette.get(kind, palette["info"])
    return ft.Container(
        content=ft.Row(
            [ft.Icon(icon, color=fg, size=16), ft.Text(label or kind.upper(), size=12, weight=ft.FontWeight.W_600, color=fg)],
            spacing=6,
            tight=True,
        ),
        bgcolor=bg,
        padding=ft.Padding(left=10, top=5, right=12, bottom=5),
        border_radius=20,
    )


def source_badge(source: str) -> ft.Container:
    """Origin is always shown in words, never by colour alone (T25)."""
    if source == "PROVIDER_ISSUED":
        return status_badge("verified", "Clinician / clinic issued")
    return status_badge("orange", "Uploaded by patient")


def demo_banner(text_value: str) -> ft.Container:
    return ft.Container(
        content=ft.Row(
            [
                ft.Icon(ft.Icons.SCIENCE, color=C.NAVY, size=18),
                ft.Text(text_value, size=12, weight=ft.FontWeight.W_700, color=C.NAVY, expand=True, no_wrap=False),
            ],
            spacing=8,
        ),
        bgcolor="#FFE9A8",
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


def error_state(message: str, on_retry=None) -> ft.Container:
    return card(
        ft.Column(
            [
                ft.Row(
                    [
                        ft.Icon(ft.Icons.ERROR, color=C.RED, size=22),
                        text("Something went wrong", size=15, weight=ft.FontWeight.W_600),
                    ],
                    spacing=8,
                ),
                text(message, size=13, color=C.MUTED),
                ft.TextButton("Try again", icon=ft.Icons.REFRESH, on_click=on_retry) if on_retry else ft.Container(),
            ],
            spacing=6,
        ),
        bgcolor=C.RED_LIGHT,
        border_color=None,
    )


def loading(message: str = "Loading…") -> ft.Control:
    return ft.Column(
        [ft.ProgressBar(), text(message, size=13, color=C.MUTED)], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=10
    )


def primary_button(
    label: str, on_click, *, icon: str | None = None, color: str = C.TEAL, disabled: bool = False, expand: bool = False
) -> ft.Button:
    return ft.Button(label, icon=icon, on_click=on_click, bgcolor=color, color=C.WHITE, disabled=disabled, expand=expand)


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
                    [ft.Icon(icon, color=fg, size=30), ft.Text(heading, size=20, weight=ft.FontWeight.BOLD, color=fg)], spacing=10
                ),
                ft.Text(body, size=14, color=C.INK),
            ],
            spacing=6,
        ),
        bgcolor=bg,
        padding=20,
        border_radius=14,
    )


def timeline_item(event, viewer_is_patient: bool) -> ft.Container:
    from athenop_shared.enums import EVENT_LABELS, REASON_MESSAGES

    label = EVENT_LABELS.get(event.event_type, event.event_type.replace("_", " ").title())
    kind = "verified" if event.outcome == "SUCCESS" else ("denied" if event.outcome == "DENIED" else "unknown")
    icon = {"SUCCESS": ft.Icons.CHECK_CIRCLE, "DENIED": ft.Icons.CANCEL}.get(event.outcome, ft.Icons.HELP)
    fg = {"SUCCESS": C.GREEN, "DENIED": C.RED}.get(event.outcome, C.AMBER)
    reason = REASON_MESSAGES.get(event.reason, "") if event.reason else ""
    when = event.occurred_at.astimezone().strftime("%d %b %Y, %H:%M") if event.occurred_at else ""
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
                            [ft.Text(label, size=14, weight=ft.FontWeight.W_600, color=C.INK), status_badge(kind, event.outcome)],
                            spacing=8,
                        ),
                        text(f"{event.actor} · {event.target}", size=12, color=C.MUTED),
                        text(reason, size=12, color=C.MUTED, italic=True) if reason else ft.Container(height=0),
                    ],
                    spacing=2,
                    expand=True,
                ),
                text(when, size=11, color=C.MUTED),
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
