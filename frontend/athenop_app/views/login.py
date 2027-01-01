"""Sign-in screen. Demo mode adds one-click role buttons (fictional accounts only). Mobile first."""

from __future__ import annotations

import flet as ft
from athenop_shared.enums import ErrorCode
from athenop_shared.rules import ApiError

from .. import components as ui
from .. import config as C
from ..i18n import FLAG_FILES, LANGUAGES
from ..state import Session

# demo account key, translation key of the role, fictional name, icon
ROLE_CARDS = (
    ("patient", "role.patient_short", "Alex Example", ft.Icons.PERSON),
    ("clinician", "role.clinician_short", "Dr. Sam Example", ft.Icons.MEDICAL_SERVICES),
    ("admin", "role.admin_short", "Robin Example", ft.Icons.ADMIN_PANEL_SETTINGS),
)


def _account_key(email: str) -> str:
    return email.split("@")[0]


async def build(s: Session) -> ft.Control:
    t = s.t
    email = ui.field(t("login.email"), hint=t("login.email_hint"), autofocus=not s.is_wide())
    password = ui.field(t("login.password"), password=True, hint=t("login.password_hint"))
    error_text = ft.Text("", color=C.RED, size=13, visible=False)
    sign_in = ui.primary_button(t("login.submit"), None, icon=ft.Icons.LOGIN, expand=True)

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
        s.snack(t("login.welcome", name=s.me.full_name), "success")
        await s.go("patient_home" if s.me.is_patient else "clinician_home")

    sign_in.on_click = do_login
    password.on_submit = do_login

    # Brand block: the logo tile, the wordmark and three short promises.
    logo = ft.Container(
        content=ft.Image(src=C.logo_file(), width=56, height=56, fit=ft.BoxFit.COVER),
        border_radius=14,
        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
    )
    brand = ft.Column(
        [
            ft.Row([logo, ft.Text(C.PRODUCT_NAME, size=32, weight=ft.FontWeight.BOLD, color=C.NAVY)], spacing=12),
            ft.Text(t("app.tagline"), size=15, color=C.MUTED),
            ft.Row(
                [
                    ui.status_badge("info", t("login.badge.deny")),
                    ui.status_badge("verified", t("login.badge.qr")),
                    ui.status_badge("pending", t("login.badge.revoke")),
                ],
                spacing=8,
                wrap=True,
            ),
            ft.Row(
                [
                    ft.Icon(ft.Icons.LOCK, color=C.TEAL, size=18),
                    ft.Text(t("login.tokens_note"), size=12, color=C.MUTED, expand=True),
                ],
                spacing=8,
            ),
            _language_row(s),
        ],
        spacing=12,
        horizontal_alignment=ft.CrossAxisAlignment.START,
    )

    form = ft.Column(
        [ui.title(t("login.title")), email, password, error_text, sign_in],
        spacing=10,
        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
    )
    if not s.cfg.demo_mode:
        form.controls.append(
            ft.Container(
                content=ft.Row(
                    [
                        ft.Icon(ft.Icons.WIFI_OFF, color=C.AMBER, size=18),
                        ft.Text(t("login.offline"), size=12, color=C.AMBER, expand=True),
                    ],
                    spacing=8,
                ),
                bgcolor=C.AMBER_LIGHT,
                padding=10,
                border_radius=10,
            )
        )
    accounts = {_account_key(a): a for a in s.cfg.demo_accounts}
    if s.cfg.demo_mode and accounts:
        form.controls += [ui.divider(), ui.section(t("login.demo_heading"))]
        for key, role_key, name, icon in ROLE_CARDS:
            if key in accounts:
                form.controls.append(_demo_card(s, key, accounts[key], role_key, name, icon, error_text))

    card_width = s.content_width(460)
    if s.is_wide():
        body = ft.Row(
            [
                ft.Container(content=brand, expand=3, padding=24),
                ft.Container(content=ui.card(form, padding=24, width=card_width), expand=4),
            ],
            spacing=10,
        )
    else:
        body = ft.Column(
            [
                ft.Container(content=brand, padding=ft.Padding(left=4, top=8, right=4, bottom=4)),
                ui.card(form, padding=18, width=card_width),
            ],
            spacing=14,
        )
    return ft.Container(content=ft.Column([body], scroll=ft.ScrollMode.AUTO, expand=True), expand=True, padding=s.pad())


def _language_row(s: Session) -> ft.Control:
    """Compact language choice on the sign-in screen: a flag button per language."""
    choices = []
    for code, name in LANGUAGES:
        active = code == s.lang
        choices.append(
            ft.Container(
                content=ft.Row(
                    [
                        ft.Image(src=FLAG_FILES[code], width=20, height=15),
                        ft.Text(code.upper(), size=12, weight=ft.FontWeight.W_700, color=C.NAVY if active else C.MUTED),
                    ],
                    spacing=6,
                    tight=True,
                ),
                bgcolor=C.SOFT_MINT if active else C.PAPER,
                border=ui.outline(1.5, C.NAVY if active else C.LINE),
                border_radius=20,
                padding=ft.Padding(left=10, top=6, right=12, bottom=6),
                on_click=lambda e, code=code: s.page.run_task(s.set_language, code),
                tooltip=name,
            )
        )
    return ft.Row(choices, spacing=6, wrap=True)


def _demo_card(s: Session, key: str, account: str, role_key: str, name: str, icon, error_text: ft.Text) -> ft.Control:
    t = s.t

    async def quick(e):
        async with s.busy(e.control):
            try:
                s.me = await s.api.login(account, C.DEMO_PASSWORD)
            except ApiError as err:
                error_text.value = _login_message(s, err)
                error_text.visible = True
                s.page.update()
                return
        await s.go("patient_home" if s.me.is_patient else "clinician_home")
        s.snack(t("login.signed_in_as_role", name=s.me.full_name, role=t(role_key)), "success")

    return ui.card(
        ft.Column(
            [
                ft.Row(
                    [ft.Icon(icon, color=C.TEAL, size=26), ui.text(t(role_key), size=15, weight=ft.FontWeight.W_600)],
                    spacing=10,
                ),
                ui.text(name, size=12, color=C.MUTED),
                ui.text(t(f"login.role_desc.{key}"), size=12, color=C.MUTED),
                ft.Row(
                    [ft.TextButton(t("login.open_demo"), icon=ft.Icons.ARROW_FORWARD, on_click=quick)],
                    alignment=ft.MainAxisAlignment.END,
                ),
            ],
            spacing=3,
        ),
        padding=14,
    )


def _login_message(s: Session, err: ApiError) -> str:
    if err.code == str(ErrorCode.TOO_MANY_REQUESTS) and s.cfg.demo_mode:
        return s.t("login.throttled_demo")
    return s.error_message(err)
