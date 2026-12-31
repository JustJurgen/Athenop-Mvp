"""Per-session state. One Session = one browser tab / one app process. The token lives only here."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

import flet as ft
from athenop_shared.client import ApiClient
from athenop_shared.models import MeView, PublicConfig
from athenop_shared.rules import ApiError

from . import components as ui
from . import config as C

DEMO_STEPS = [
    ("request", "Clinician requests one document"),
    ("approve", "Patient approves it"),
    ("qr", "Patient shows the QR code"),
    ("verify", "Clinician verifies the code"),
    ("activity", "Review the activity log"),
    ("revoke", "Revoke and watch the next check fail"),
]


class Session:
    def __init__(self, page: ft.Page):
        self.page = page
        self.api = ApiClient(C.API_URL, timeout=C.REQUEST_TIMEOUT)
        self.cfg = PublicConfig(product=C.PRODUCT_NAME, version="", demo_mode=False)
        self.me: MeView | None = None
        self.completed: set[str] = set()
        self.view_name = "home"
        self.params: dict = {}
        self.clipboard = ft.Clipboard()
        self.file_picker = ft.FilePicker()
        self.content = ft.Container(
            expand=True, padding=ft.Padding(left=20, top=14, right=20, bottom=14), alignment=ft.Alignment.TOP_CENTER
        )
        self.page_title = ft.Text(C.PRODUCT_NAME, size=18, weight=ft.FontWeight.BOLD, color=C.WHITE)
        self.nav = ft.NavigationBar(selected_index=0, on_change=self._on_nav, bgcolor=C.WHITE)

    # ------------------------------------------------------------------ boot
    async def boot(self) -> None:
        p = self.page
        p.title = C.PRODUCT_NAME
        p.theme = ui.make_theme(dark=False)
        p.dark_theme = ui.make_theme(dark=True)
        p.theme_mode = ft.ThemeMode.LIGHT
        p.bgcolor = C.PAPER
        p.padding = 0
        p.services.append(self.clipboard)  # Flet 1.x: Clipboard and FilePicker are page services
        p.services.append(self.file_picker)
        try:
            self.cfg = await self.api.config()
        except ApiError:
            self.cfg = PublicConfig(product=C.PRODUCT_NAME, version="", demo_mode=False)  # backend unreachable: no quick-login
        if self.api.is_signed_in:
            await self.render_home()
        else:
            await self.render_login()

    # ------------------------------------------------------------------ helpers
    def is_wide(self) -> bool:
        return (self.page.width or 800) >= 760

    def snack(self, message: str, kind: str = "info") -> None:
        fg, bg = {
            "info": (C.WHITE, C.TEAL),
            "success": (C.WHITE, C.GREEN),
            "error": (C.WHITE, C.RED),
            "warn": (C.NAVY, "#FFE9A8"),
        }.get(kind, (C.WHITE, C.TEAL))
        icon = {"info": ft.Icons.INFO, "success": ft.Icons.CHECK_CIRCLE, "error": ft.Icons.ERROR, "warn": ft.Icons.WARNING}.get(
            kind, ft.Icons.INFO
        )
        self.page.show_dialog(
            ft.SnackBar(
                content=ft.Row([ft.Icon(icon, color=fg), ft.Text(message, color=fg)], spacing=8),
                bgcolor=bg,
                show_close_icon=True,
                close_icon_color=fg,
            )
        )

    async def confirm(self, title: str, body: str, confirm_label: str = "Confirm", danger: bool = False) -> bool:
        answer: asyncio.Future[bool] = asyncio.get_running_loop().create_future()

        def done(value: bool):
            answer.set_result(value)
            self.page.pop_dialog()

        self.page.show_dialog(
            ft.AlertDialog(
                title=ft.Text(title, weight=ft.FontWeight.BOLD),
                content=ft.Text(body),
                actions=[
                    ft.TextButton("Cancel", on_click=lambda e: done(False)),
                    ft.Button(confirm_label, bgcolor=C.RED if danger else C.TEAL, color=C.WHITE, on_click=lambda e: done(True)),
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
        for key, label in DEMO_STEPS:
            if key not in self.completed:
                return label
        return "All steps done. Reset the demo from the website to run it again."

    # ------------------------------------------------------------------ navigation
    async def go(self, view_name: str, **params) -> None:
        self.view_name, self.params = view_name, params
        await self.render_home()

    async def _on_nav(self, e) -> None:
        idx = e.control.selected_index
        destinations = self.nav.destinations or []
        if 0 <= idx < len(destinations) and destinations[idx].data:
            await self.go(destinations[idx].data)

    async def render_login(self) -> None:
        from .views import login

        self.me = None
        self.page.appbar = None
        self.page.navigation_bar = None
        self.page.floating_action_button = None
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
        if self.me.is_patient:
            destinations = [
                ft.NavigationBarDestination(icon=ft.Icons.HOME, label="Home", data="patient_home"),
                ft.NavigationBarDestination(icon=ft.Icons.INBOX, label="Requests", data="patient_inbox"),
                ft.NavigationBarDestination(icon=ft.Icons.QR_CODE, label="Permissions", data="patient_consents"),
                ft.NavigationBarDestination(icon=ft.Icons.HISTORY, label="Activity", data="patient_activity"),
            ]
            labels = [d.data for d in destinations]
        else:
            destinations = [
                ft.NavigationBarDestination(icon=ft.Icons.HOME, label="Home", data="clinician_home"),
                ft.NavigationBarDestination(icon=ft.Icons.SEND, label="Requests", data="clinician_requests"),
                ft.NavigationBarDestination(icon=ft.Icons.QR_CODE_SCANNER, label="Verify", data="clinician_verify"),
            ]
            labels = [d.data for d in destinations]
            if self.me.has_role("CLINIC_ADMIN"):
                destinations.append(
                    ft.NavigationBarDestination(icon=ft.Icons.ADMIN_PANEL_SETTINGS, label="Clinic events", data="admin_events")
                )
                labels.append("admin_events")
        self.nav.destinations = destinations
        self.nav.selected_index = labels.index(self.view_name) if self.view_name in labels else 0

        # Demo-only role switch (one click: patient -> clinician -> admin).
        actions: list[ft.Control] = []
        if self.cfg.demo_mode:
            actions.append(self._role_switcher())
        actions.append(ft.IconButton(icon=ft.Icons.LOGOUT, tooltip="Sign out", icon_color=C.WHITE, on_click=self._logout))

        self.page.appbar = ft.AppBar(
            title=ft.Row([ft.Icon(ft.Icons.HEALTH_AND_SAFETY, color="#9BE4D5", size=22), self.page_title], spacing=10),
            bgcolor=C.NAVY,
            color=C.WHITE,
            actions=actions,
            elevation=0,
        )
        self.page.navigation_bar = self.nav

        builder = builders.get(self.view_name, patient.home if self.me.is_patient else clinician.home)
        self.content.content = ui.loading()
        self.page.controls = [self._demo_stack(), self.content]
        self.page.update()
        try:
            await builder(self, self.content)
        except ApiError as err:
            self.content.content = ui.error_state(err.user_message, on_retry=lambda e: self.go(self.view_name, **self.params))
            self.page.update()

    def _demo_stack(self) -> ft.Control:
        banner = ui.demo_banner(self.cfg.demo_banner) if self.cfg.demo_mode and self.cfg.demo_banner else ft.Container(height=0)
        return ft.Column([banner], spacing=0)

    def _role_switcher(self) -> ft.Control:

        accounts = {a.split("@")[0]: a for a in self.cfg.demo_accounts}
        items = []
        for key, label, icon in (
            ("patient", "Patient (Alex)", ft.Icons.PERSON),
            ("clinician", "Clinician (Dr. Sam)", ft.Icons.MEDICAL_SERVICES),
            ("admin", "Clinic admin (Robin)", ft.Icons.ADMIN_PANEL_SETTINGS),
        ):
            if key in accounts:
                items.append(
                    ft.PopupMenuItem(
                        content=ft.Text(f"Continue as {label}"),
                        icon=icon,
                        data=accounts[key],
                        on_click=lambda e, email=accounts[key]: self.page.run_task(self._switch_role, email),
                    )
                )
        if not items:
            return ft.Container()
        return ft.PopupMenuButton(
            items=items,
            content=ft.Container(
                padding=ft.Padding(left=12, top=6, right=12, bottom=6),
                bgcolor=C.TEAL,
                border_radius=20,
                content=ft.Row(
                    [
                        ft.Icon(ft.Icons.SWITCH_ACCOUNT, color=C.WHITE, size=16),
                        ft.Text("Switch role", color=C.WHITE, size=12, weight=ft.FontWeight.W_600),
                    ],
                    spacing=6,
                ),
            ),
        )

    async def _switch_role(self, email: str) -> None:
        try:
            await self.api.login(email, C.DEMO_PASSWORD)
        except ApiError as err:
            self.snack(err.user_message, "error")
            return
        self.me = await self.api.me()
        await self.go("patient_home" if self.me.is_patient else "clinician_home")
        self.snack(f"Signed in as {self.me.full_name}", "success")

    async def _logout(self, e=None) -> None:
        try:
            await self.api.logout()
        except ApiError:
            pass
        self.completed = set()
        await self.render_login()
