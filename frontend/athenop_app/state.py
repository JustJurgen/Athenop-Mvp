"""Per-session state. One Session = one browser tab / one app process. The token lives only here.

Also owns the language: `s.t("key")` gives a text in the visitor's language. The language comes
from `?lang=nl` (the website's demo button adds it), else from what the visitor chose earlier,
else English. `?role=patient|clinician|admin` signs straight into a demo role (demo mode only).
"""

from __future__ import annotations

import asyncio
import contextlib
from contextlib import asynccontextmanager

import flet as ft
from athenop_shared.client import ApiClient
from athenop_shared.models import MeView, PublicConfig
from athenop_shared.rules import ApiError

from . import components as ui
from . import config as C
from .i18n import DEFAULT, FLAG_FILES, LANGUAGES, language_name, translate

DEMO_STEPS = [
    "demo.step.request",
    "demo.step.approve",
    "demo.step.qr",
    "demo.step.verify",
    "demo.step.activity",
    "demo.step.revoke",
]
DEMO_ROLE_ACCOUNTS = {"patient": "patient@demo.test", "clinician": "clinician@demo.test", "admin": "admin@demo.test"}
MAX_CONTENT_WIDTH = 960  # px: wider screens get the content centred
ROLE_KEYS = {
    "patient@demo.test": "role.patient",
    "clinician@demo.test": "role.clinician",
    "admin@demo.test": "role.admin",
}


class Session:
    def __init__(self, page: ft.Page):
        self.page = page
        self.api = ApiClient(C.API_URL, timeout=C.REQUEST_TIMEOUT)
        self.cfg = PublicConfig(product=C.PRODUCT_NAME, version="", demo_mode=False)
        self.me: MeView | None = None
        self.completed: set[str] = set()
        self.view_name = "home"
        self.params: dict = {}
        self.lang = DEFAULT
        self._rendered_width = 0.0
        self.clipboard = ft.Clipboard()
        self.file_picker = ft.FilePicker()
        self.prefs = ft.SharedPreferences()  # remembers the language on this device
        self.content = ft.Container(expand=True, padding=ft.Padding(left=16, top=12, right=16, bottom=12))
        self.page_title = ft.Text(
            C.PRODUCT_NAME,
            size=16,
            weight=ft.FontWeight.BOLD,
            color=C.WHITE,
            max_lines=1,
            overflow=ft.TextOverflow.ELLIPSIS,
            expand=True,
        )
        self.nav = ui.SafeNavigationBar(selected_index=0, on_change=self._on_nav, bgcolor=C.WHITE)
        self.nav.preferred_index = 0  # the tab of the view on screen; not a Flet field

    # ------------------------------------------------------------------ language
    def t(self, key: str, **placeholders) -> str:
        return translate(self.lang, key, **placeholders)

    async def set_language(self, code: str) -> None:
        """Switch language and redraw whatever is on screen."""
        if code == self.lang:
            return
        self.lang = code
        with contextlib.suppress(
            Exception
        ):  # storage unavailable (e.g. a locked-down browser): the choice lasts for this session
            await self.prefs.set("athenop_lang", code)
        if self.me is None:
            await self.render_login()
        else:
            await self.render()

    def _language_menu(self) -> ft.Control:
        items = [
            ft.PopupMenuItem(
                content=ft.Row(
                    [
                        ft.Image(src=FLAG_FILES[code], width=22, height=16.5),
                        ft.Text(name, size=14, color=C.NAVY if code != self.lang else C.TEAL),
                        ft.Icon(ft.Icons.CHECK, size=16, color=C.TEAL) if code == self.lang else ft.Container(width=16),
                    ],
                    spacing=10,
                ),
                on_click=lambda e, code=code: self.page.run_task(self.set_language, code),
            )
            for code, name in LANGUAGES
        ]
        return ft.PopupMenuButton(
            items=items,
            tooltip=f"{self.t('action.language')}: {language_name(self.lang)}",
            content=ft.Container(
                width=62,
                height=40,
                alignment=ft.Alignment.CENTER,
                content=ft.Row(
                    [
                        ft.Image(src=FLAG_FILES[self.lang], width=22, height=16.5),
                        ft.Icon(ft.Icons.ARROW_DROP_DOWN, color=C.WHITE, size=20),
                    ],
                    spacing=2,
                    tight=True,
                ),
            ),
        )

    # ------------------------------------------------------------------ boot
    async def boot(self) -> None:
        p = self.page
        p.title = C.PRODUCT_NAME
        font = C.ASSETS_DIR / "fonts" / "Inter-Variable.ttf"
        if font.is_file():  # one variable file for every weight; works in the browser and in packaged apps
            p.fonts = {C.FONT_NAME: "fonts/Inter-Variable.ttf"}
        p.theme = ui.make_theme(dark=False)
        p.dark_theme = ui.make_theme(dark=True)
        p.theme_mode = ft.ThemeMode.LIGHT
        p.bgcolor = C.NAVY
        p.padding = 0
        p.services.append(self.clipboard)  # Flet 1.x: Clipboard, FilePicker and SharedPreferences are page services
        p.services.append(self.file_picker)
        p.services.append(self.prefs)
        p.on_resize = self._on_resize
        query = p.query.to_dict if p.query else {}
        self.lang = self._valid_language(query.get("lang")) or await self._remembered_language() or DEFAULT
        await self._splash()  # in the visitor's language: ?lang=nl opens with a Dutch start screen
        try:
            self.cfg = await self.api.config()
        except ApiError:
            self.cfg = PublicConfig(
                product=C.PRODUCT_NAME, version="", demo_mode=False
            )  # backend unreachable: no quick-login
        await self._quick_entry(query.get("role"))
        if self.api.is_signed_in:
            await self.render_home()
        else:
            await self.render_login()

    @staticmethod
    def _valid_language(code) -> str | None:
        return code if code in dict(LANGUAGES) else None

    async def _remembered_language(self) -> str | None:
        with contextlib.suppress(Exception):  # nothing stored yet, or storage unavailable
            return self._valid_language(await self.prefs.get("athenop_lang"))
        return None

    async def _quick_entry(self, role) -> None:
        """`?role=patient` from the website's demo page: enter as that demo role, as the Open-demo buttons do."""
        email = DEMO_ROLE_ACCOUNTS.get(role or "")
        if not (self.cfg.demo_mode and email and email in self.cfg.demo_accounts and not self.api.is_signed_in):
            return
        try:
            self.me = await self.api.login(email, C.DEMO_PASSWORD)
        except ApiError:
            pass  # the sign-in screen explains; nothing is bypassed

    async def _splash(self) -> None:
        """Branded start screen while the app contacts the server."""
        tile = ft.Container(
            content=ft.Image(src=C.logo_file(), width=104, height=104, fit=ft.BoxFit.COVER),
            border_radius=26,
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        )
        self.page.controls = [
            ft.Container(
                content=ft.Column(
                    [
                        ft.Row([tile], alignment=ft.MainAxisAlignment.CENTER),
                        ft.Text(C.PRODUCT_NAME, size=30, weight=ft.FontWeight.BOLD, color=C.WHITE),
                        ft.Text(
                            self.t("app.tagline"), size=13, color=C.SOFT_MINT, text_align=ft.TextAlign.CENTER, width=300
                        ),
                        ft.ProgressRing(color=C.MINT, bgcolor=C.NAVY_SOFT, width=26, height=26, stroke_width=2.5),
                    ],
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                    spacing=14,
                ),
                alignment=ft.Alignment.CENTER,
                expand=True,
                bgcolor=C.NAVY,
            )
        ]
        self.page.update()
        await asyncio.sleep(0.8)

    # ------------------------------------------------------------------ helpers
    def is_wide(self) -> bool:
        return self.page_width() >= 760

    def page_width(self) -> float:
        return self.page.width or 800

    def pad(self) -> int:
        return 12 if self.page_width() < 600 else 20

    def content_width(self, maximum: float = 560) -> float:
        """Width for a form or card that must fit on a phone (never wider than the screen)."""
        return min(maximum, self.page_width() - 2 * self.pad() - 8)

    def content_margin(self) -> ft.Margin:
        """On a tablet or desktop the content is centred in a readable column; on a phone it fills the screen."""
        side = max(0.0, (self.page_width() - MAX_CONTENT_WIDTH) / 2)
        return ft.Margin(left=side, top=0, right=side, bottom=0)

    def snack(self, message: str, kind: str = "info") -> None:
        fg, bg = {
            "info": (C.WHITE, C.NAVY),
            "success": (C.WHITE, C.TEAL),
            "error": (C.WHITE, C.RED),
            "warn": (C.NAVY, C.AMBER_LIGHT),
        }.get(kind, (C.WHITE, C.NAVY))
        icon = {
            "info": ft.Icons.INFO,
            "success": ft.Icons.CHECK_CIRCLE,
            "error": ft.Icons.ERROR,
            "warn": ft.Icons.WARNING,
        }.get(kind, ft.Icons.INFO)
        self.page.show_dialog(
            ft.SnackBar(
                content=ft.Row([ft.Icon(icon, color=fg), ft.Text(message, color=fg, expand=True)], spacing=8),
                bgcolor=bg,
                show_close_icon=True,
                close_icon_color=fg,
            )
        )

    async def copy_text(self, text: str, copied_key: str) -> None:
        """Copy to the clipboard. A browser that refuses (no permission, tab in the background) gets a
        clear message instead of a ten-second timeout and an error in the server log."""
        try:
            await self.clipboard.set(text)
        except Exception:  # noqa: BLE001 - Flet raises TimeoutException when the browser does not answer
            self.snack(self.t("common.clipboard_blocked"), "warn")
            return
        self.snack(self.t(copied_key), "info")

    def error_message(self, err: ApiError) -> str:
        """A safe message in the visitor's language for an API error (by code, English fallback)."""
        key = f"error.{err.code}"
        from .i18n import S

        return self.t(key) if key in S else err.user_message

    async def confirm(self, title: str, body: str, confirm_label: str, *, danger: bool = False) -> bool:
        answer: asyncio.Future[bool] = asyncio.get_running_loop().create_future()

        def done(value: bool):
            answer.set_result(value)
            self.page.pop_dialog()

        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text(title, weight=ft.FontWeight.BOLD),
                content=ft.Text(body),
                actions=[
                    ft.TextButton(self.t("common.cancel"), on_click=lambda e: done(False)),
                    ft.Button(
                        confirm_label, bgcolor=C.RED if danger else C.NAVY, color=C.WHITE, on_click=lambda e: done(True)
                    ),
                ],
                actions_alignment=ft.MainAxisAlignment.END,
            )
        )
        return await answer

    @asynccontextmanager
    async def busy(self, *controls: ft.Control):
        for c in controls:
            c.disabled = True
        self.page.update()
        try:
            yield
        finally:
            for c in controls:
                c.disabled = False
            self.page.update()

    def mark_step(self, step: str) -> None:
        self.completed.add(step)

    def step_hint(self) -> str:
        for key in DEMO_STEPS:
            if key not in self.completed:
                return self.t(key)
        return self.t("demo.all_done")

    # ------------------------------------------------------------------ navigation
    async def go(self, view_name: str, **params) -> None:
        self.view_name, self.params = view_name, params
        await self.render_home()

    async def _on_nav(self, e) -> None:
        idx = e.control.selected_index
        destinations = self.nav.destinations or []
        if not (0 <= idx < len(destinations)) or not destinations[idx].data:
            await self.render()  # a tab index the bar no longer has: put the bar back on the view on screen
            return
        await self.go(destinations[idx].data)

    async def render_login(self) -> None:
        from .views import login

        self.me = None
        self.page.appbar = None
        self.page.navigation_bar = None
        self.page.floating_action_button = None
        self.page.bgcolor = C.PAPER
        self.page.controls = [await login.build(self)]
        self.page.update()

    async def render_home(self) -> None:
        await self.render(None)

    async def render(self, body: ft.Control | None = None) -> None:
        """Draw the shell around `body`. When body is None, the active view builds itself."""
        from .views import admin, clinician, patient

        if self.me is None:
            await self.render_login()
            return
        builders = {
            "patient_home": patient.home,
            "patient_inbox": patient.inbox,
            "patient_request": patient.request_detail,
            "patient_consents": patient.consents,
            "patient_qr": patient.show_qr,
            "patient_activity": patient.activity,
            "clinician_home": clinician.home,
            "clinician_new_request": clinician.new_request,
            "clinician_requests": clinician.requests,
            "clinician_verify": clinician.verify,
            "clinician_result": clinician.result,
            "admin_events": admin.events,
        }
        t = self.t
        if self.me.is_patient:
            destinations = [
                ft.NavigationBarDestination(icon=ft.Icons.HOME, label=t("nav.home"), data="patient_home"),
                ft.NavigationBarDestination(icon=ft.Icons.INBOX, label=t("nav.requests"), data="patient_inbox"),
                ft.NavigationBarDestination(icon=ft.Icons.QR_CODE, label=t("nav.permissions"), data="patient_consents"),
                ft.NavigationBarDestination(icon=ft.Icons.HISTORY, label=t("nav.activity"), data="patient_activity"),
            ]
        else:
            destinations = [
                ft.NavigationBarDestination(icon=ft.Icons.HOME, label=t("nav.home"), data="clinician_home"),
                ft.NavigationBarDestination(icon=ft.Icons.SEND, label=t("nav.requests"), data="clinician_requests"),
                ft.NavigationBarDestination(
                    icon=ft.Icons.QR_CODE_SCANNER, label=t("nav.verify"), data="clinician_verify"
                ),
            ]
            if self.me.has_role("CLINIC_ADMIN"):
                destinations.append(
                    ft.NavigationBarDestination(
                        icon=ft.Icons.ADMIN_PANEL_SETTINGS, label=t("nav.clinic_events"), data="admin_events"
                    )
                )
        labels = [d.data for d in destinations]
        self.nav.destinations = destinations
        self.nav.selected_index = labels.index(self.view_name) if self.view_name in labels else 0
        self.nav.preferred_index = self.nav.selected_index

        compact = self.page_width() < 600  # a phone: fewer buttons in the bar, sign-out lives in the role menu
        actions: list[ft.Control] = [self._language_menu()]
        if self.cfg.demo_mode:
            actions.append(self._role_switcher(with_sign_out=compact))
        if not (compact and self.cfg.demo_mode):
            actions.append(
                ft.IconButton(
                    icon=ft.Icons.LOGOUT, tooltip=t("action.sign_out"), icon_color=C.WHITE, on_click=self._logout
                )
            )

        logo = ft.Container(
            content=ft.Image(src=C.logo_file(), width=28, height=28, fit=ft.BoxFit.COVER),
            border_radius=7,
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        )
        self.page_title.value = self.me.full_name
        self.page_title.size = 15 if compact else 16
        self.page.appbar = ft.AppBar(
            title=ft.Row([logo, self.page_title], spacing=10, expand=True),
            bgcolor=C.NAVY,
            color=C.WHITE,
            actions=actions,
            elevation=0,
        )
        self.page.navigation_bar = self.nav

        builder = builders.get(self.view_name, patient.home if self.me.is_patient else clinician.home)
        self.content.padding = ft.Padding(left=self.pad(), top=12, right=self.pad(), bottom=12)
        self.content.margin = self.content_margin()
        self._rendered_width = self.page_width()
        self.content.content = ui.loading(t)
        self.page.bgcolor = C.PAPER
        self.page.controls = [self._demo_stack(), self.content]
        self.page.update()
        try:
            await builder(self, self.content)
        except ApiError as err:
            self.content.content = ui.error_state(
                t, self.error_message(err), on_retry=lambda e: self.go(self.view_name, **self.params)
            )
            self.page.update()

    def _demo_stack(self) -> ft.Control:
        banner = ui.demo_banner(self.t) if self.cfg.demo_mode else ft.Container(height=0)
        return ft.Column([banner], spacing=0)

    def _role_switcher(self, with_sign_out: bool = False) -> ft.Control:
        accounts = {a.split("@")[0]: a for a in self.cfg.demo_accounts}
        icons = {
            "patient": ft.Icons.PERSON,
            "clinician": ft.Icons.MEDICAL_SERVICES,
            "admin": ft.Icons.ADMIN_PANEL_SETTINGS,
        }
        items: list[ft.PopupMenuItem] = []
        for key in ("patient", "clinician", "admin"):
            email = DEMO_ROLE_ACCOUNTS[key]
            if key in accounts:
                items.append(
                    ft.PopupMenuItem(
                        content=ft.Text(self.t("role.continue_as", role=self.t(f"role.{key}"))),
                        icon=icons[key],
                        data=email,
                        on_click=lambda e, email=email: self.page.run_task(self._switch_role, email),
                    )
                )
        if with_sign_out:
            items.append(
                ft.PopupMenuItem(
                    content=ft.Text(self.t("action.sign_out"), color=C.RED),
                    icon=ft.Icons.LOGOUT,
                    data="__sign_out__",
                    on_click=lambda e: self.page.run_task(self._logout, e),
                )
            )
        if not items:
            return ft.Container()
        compact = self.page_width() < 600  # a phone: a short label, so the user's name is not cut off in the bar
        label = self.t("action.switch_role.short") if compact else self.t("action.switch_role")
        return ft.PopupMenuButton(
            items=items,
            tooltip=self.t("action.switch_role"),
            content=ft.Container(
                padding=ft.Padding(left=12, top=8, right=12, bottom=8),
                bgcolor=C.MINT,
                border_radius=22,
                content=ft.Row(
                    [
                        ft.Icon(ft.Icons.SWITCH_ACCOUNT, color=C.NAVY, size=16),
                        ft.Text(label, color=C.NAVY, size=12, weight=ft.FontWeight.W_700),
                    ],
                    spacing=6,
                    tight=True,
                ),
            ),
        )

    async def _switch_role(self, email: str) -> None:
        try:
            await self.api.login(email, C.DEMO_PASSWORD)
        except ApiError as err:
            self.snack(self.error_message(err), "error")
            return
        self.me = await self.api.me()
        await self.go("patient_home" if self.me.is_patient else "clinician_home")
        self.snack(self.t("common.signed_in_as", name=self.me.full_name), "success")

    def _on_resize(self, e=None) -> None:
        self.page.run_task(self._relayout)

    async def _relayout(self) -> None:
        """Redraw only when the width really changed (resize events also fire while the page starts)."""
        await asyncio.sleep(0.3)
        if self.me is not None and abs(self.page_width() - self._rendered_width) > 1:
            await self.render()

    async def _logout(self, e=None) -> None:
        try:
            await self.api.logout()
        except ApiError:
            pass
        self.completed = set()
        await self.render_login()
