"""Sign-in screen. Demo mode adds one-click role buttons (fictional accounts only)."""

from __future__ import annotations

import flet as ft
from athenop_shared.enums import ErrorCode
from athenop_shared.rules import ApiError

from .. import components as ui
from .. import config as C
from ..state import Session


def _account_key(email: str) -> str:
    return email.split("@")[0]


def _login_message(s: Session, err: ApiError) -> str:
    """A paused account needs an action, not only "try again" - certainly during a demo."""
    if err.code == str(ErrorCode.TOO_MANY_REQUESTS) and s.cfg.demo_mode:
        return (
            "Too many failed sign-ins. For security, signing in is paused for up to 15 minutes. "
            "(Local demo: run ./start.sh --reset to continue immediately.)"
        )
    return err.user_message


ROLE_CARDS = [
    ("patient", "Patient", "Alex Example", "Approves, shows the QR code, revokes.", ft.Icons.PERSON),
    ("clinician", "Clinician", "Dr. Sam Example", "Requests one document and verifies the code.", ft.Icons.MEDICAL_SERVICES),
    ("admin", "Clinic admin", "Robin Example", "Sees the clinic's audit trail.", ft.Icons.ADMIN_PANEL_SETTINGS),
]


async def build(s: Session) -> ft.Control:
    email = ui.field("Email", hint="you@example.org", autofocus=True)
    password = ui.field("Password", password=True, hint="Your password")
    error_text = ft.Text("", color=C.RED, size=13, visible=False)
    sign_in = ui.primary_button("Sign in", None, icon=ft.Icons.LOGIN, expand=True)

    async def do_login(e=None):
        error_text.visible = False
        async with s.busy(sign_in):
            try:
                s.me = await s.api.login(email.value or "", password.value or "")
            except ApiError as err:
                error_text.value = _login_message(s, err)
                error_text.visible = True
                s.page.update()
                return
        s.snack(f"Welcome, {s.me.full_name}", "success")
        await s.go("patient_home" if s.me.is_patient else "clinician_home")

    sign_in.on_click = do_login
    password.on_submit = do_login

    demo_section: list[ft.Control] = []
    accounts = {_account_key(a): a for a in s.cfg.demo_accounts}
    if s.cfg.demo_mode and accounts:
        cards = []
        for key, role, name, description, icon in ROLE_CARDS:
            if key not in accounts:
                continue

            async def quick(e, acc=accounts[key], role=role):
                async with s.busy(e.control):
                    try:
                        s.me = await s.api.login(acc, C.DEMO_PASSWORD)
                    except ApiError as err:
                        error_text.value = _login_message(s, err)
                        error_text.visible = True
                        s.page.update()
                        return
                await s.go("patient_home" if s.me.is_patient else "clinician_home")
                s.snack(f"Signed in as {s.me.full_name} ({role})", "success")

            cards.append(
                ft.Container(
                    content=ft.Column(
                        [
                            ft.Icon(icon, color=C.TEAL, size=28),
                            ui.text(role, size=15, weight=ft.FontWeight.W_600),
                            ui.text(name, size=12, color=C.MUTED),
                            ui.text(description, size=12, color=C.MUTED),
                            ft.TextButton("Open demo", icon=ft.Icons.ARROW_FORWARD, on_click=quick),
                        ],
                        spacing=4,
                        horizontal_alignment=ft.CrossAxisAlignment.START,
                    ),
                    bgcolor=C.WHITE,
                    border=ui.outline(1, C.LINE),
                    border_radius=14,
                    padding=16,
                    expand=True,
                )
            )
        demo_section = [
            ui.divider(),
            ui.section("TRY THE DEMO - FICTIONAL ACCOUNTS, NOTHING IS REAL"),
            ft.Row(cards, spacing=12),
        ]

    offline = ft.Container()
    if not s.cfg.demo_mode:
        offline = ft.Container(
            content=ft.Row(
                [
                    ft.Icon(ft.Icons.WIFI_OFF, color=C.AMBER, size=18),
                    ui.text("The demo server is not reachable. Sign in against a running backend.", size=12, color=C.AMBER),
                ],
                spacing=8,
            ),
            bgcolor=C.AMBER_LIGHT,
            padding=10,
            border_radius=10,
        )

    left = ft.Column(
        [
            ft.Row(
                [
                    ft.Icon(ft.Icons.HEALTH_AND_SAFETY, color=C.TEAL, size=40),
                    ft.Text(C.PRODUCT_NAME, size=34, weight=ft.FontWeight.BOLD, color=C.NAVY),
                ],
                spacing=12,
            ),
            ui.text(
                "Patient-controlled permission for one document, one clinician, one purpose, one period. Every step leaves a record the patient can see.",
                size=16,
                color=C.MUTED,
            ),
            ft.Container(height=8),
            ft.Row(
                [
                    ui.status_badge("verified", "Deny by default"),
                    ui.status_badge("info", "One-time QR"),
                    ui.status_badge("orange", "Revocable"),
                ],
                spacing=8,
                wrap=True,
                tight=True,
            ),
            ft.Container(height=12),
            ft.Row(
                [
                    ft.Icon(ft.Icons.LOCK, color=C.TEAL, size=18),
                    ui.text(
                        "Tokens expire and are stored hashed. This demo never uses real patient data.", size=12, color=C.MUTED
                    ),
                ],
                spacing=8,
            ),
        ],
        spacing=10,
        horizontal_alignment=ft.CrossAxisAlignment.START,
    )

    form = ft.Column(
        [ui.title("Sign in"), email, password, error_text, sign_in, offline] + demo_section,
        spacing=10,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )

    body = ft.Row(
        [
            ft.Container(content=left, expand=3, padding=24),
            ft.Container(content=ui.card(form, padding=24, width=460), expand=4, alignment=ft.Alignment.CENTER),
        ]
        if s.is_wide()
        else [ft.Container(content=ft.Column([left, form], spacing=20), expand=True, padding=16)],
        spacing=10,
    )
    banner = ui.demo_banner(s.cfg.demo_banner) if s.cfg.demo_mode and s.cfg.demo_banner else ft.Container(height=0)
    return ft.Column([banner, ft.Container(content=body, expand=True, alignment=ft.Alignment.CENTER)], spacing=0)
