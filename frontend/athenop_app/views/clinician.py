"""Clinician screens: home, patients, new request, own requests, verify (paste token), result."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import flet as ft
from athenop_shared.enums import Purpose
from athenop_shared.models import VerifyResponse
from athenop_shared.rules import ApiError

from .. import components as ui
from .. import config as C
from ..state import Session
from .patient import _purpose, _when


async def home(s: Session, box: ft.Container) -> None:
    s.page_title.value = f"{C.PRODUCT_NAME} - {s.me.full_name}"
    org = next((m for m in s.me.memberships if m.get("is_active")), None)
    patients = await s.api.list_patients()
    requests = await s.api.list_access_requests()
    approved = [r for r in requests if r.status == "APPROVED"]
    items = [
        ui.full_width(
            ui.card(
                ft.Column(
                    [
                        ui.text("SIGNED IN AT", size=11, color=C.MUTED),
                        ui.text(org["organisation_name"] if org else "-", size=16, weight=ft.FontWeight.W_600),
                        ui.text(
                            "You can only request documents of patients linked to this clinic. One document, one purpose, one period.",
                            size=12,
                            color=C.MUTED,
                        ),
                    ],
                    spacing=2,
                ),
                bgcolor=C.TEAL_LIGHT,
                border_color=None,
            )
        ),
        ft.Row(
            [ui.title("Linked patients"), ui.status_badge("info", f"{len(patients)}")],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        ),
        *([_patient_row(s, p) for p in patients] or [ui.empty_state(ft.Icons.PERSON, "No linked patients")]),
        ui.divider(),
        ui.title("Quick actions"),
        _action_row(
            s,
            ft.Icons.SEND,
            "Request one document",
            "Pick a patient, a document, a purpose and an expiry.",
            "clinician_new_request",
        ),
        _action_row(
            s, ft.Icons.QR_CODE_SCANNER, "Verify a code", "Paste the token from the patient's QR code.", "clinician_verify"
        ),
        _action_row(
            s, ft.Icons.LIST, "My requests", f"{len(requests)} request(s), {len(approved)} approved", "clinician_requests"
        ),
    ]
    if s.cfg.demo_mode:
        items += [ui.divider(), _clinician_guide(s)]
    box.content = ft.Column(items, spacing=10, scroll=ft.ScrollMode.AUTO)
    s.page.update()


def _clinician_guide(s: Session) -> ft.Control:
    if not s.cfg.demo_mode:
        return ft.Container(height=0)
    hint = "1. Request the medication list for Alex Example.  2. Use 'Switch role' to continue as the patient and approve it.  3. Back as clinician: open the patient's QR code token and verify it."
    return ui.card(
        ft.Column([ui.section("DEMO SCRIPT"), ui.text(hint, size=13)], spacing=4), bgcolor=C.TEAL_LIGHT, border_color=None
    )


def _patient_row(s: Session, p) -> ft.Control:
    async def open(e):
        await s.go("clinician_new_request", patient_id=p.id)

    return ui.card(
        ft.Row(
            [
                ft.Icon(ft.Icons.PERSON, color=C.TEAL, size=24),
                ft.Column(
                    [
                        ui.text(p.display_name, size=14, weight=ft.FontWeight.W_600),
                        ui.text(
                            f"Ref {p.patient_ref}" + (f" · clinic ref {p.clinic_patient_ref}" if p.clinic_patient_ref else ""),
                            size=12,
                            color=C.MUTED,
                        ),
                    ],
                    spacing=2,
                    expand=True,
                ),
                ft.Button(
                    "Request document",
                    icon=ft.Icons.SEND,
                    bgcolor=C.TEAL_LIGHT,
                    color=C.TEAL,
                    on_click=lambda e: s.page.run_task(open, e),
                ),
            ],
            spacing=12,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )
    )


def _action_row(s: Session, icon: str, title: str, subtitle: str, target: str) -> ft.Control:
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


# --------------------------------------------------------------------------- new request


async def new_request(s: Session, box: ft.Container) -> None:
    s.page_title.value = "Request one document"
    patients = await s.api.list_patients()
    patient_id = s.params.get("patient_id") or (patients[0].id if patients else None)

    form_width = 560
    patient_dd = ft.Dropdown(label="Patient", border=ft.OutlineInputBorder(), filled=True, bgcolor=C.WHITE, width=form_width)
    docs_dd = ft.Dropdown(
        label="Document (exactly one)", border=ft.OutlineInputBorder(), filled=True, bgcolor=C.WHITE, width=form_width
    )
    docs_cache: list = []
    purpose_dd = ft.Dropdown(
        label="Purpose",
        value=str(Purpose.TREATMENT),
        options=[ft.dropdown.Option(str(p), label) for p, label in C.PURPOSE_LABELS.items()],
        border=ft.OutlineInputBorder(),
        filled=True,
        bgcolor=C.WHITE,
        width=form_width,
    )
    hours = ft.TextField(
        label="Access valid for (hours)",
        value="72",
        keyboard_type=ft.KeyboardType.NUMBER,
        border=ft.OutlineInputBorder(),
        filled=True,
        bgcolor=C.WHITE,
        width=220,
    )
    error_text = ft.Text("", color=C.RED, size=13, visible=False)
    submit = ui.primary_button("Send request to patient", None, icon=ft.Icons.SEND)
    preview = ft.Container()

    patient_dd.options = [ft.dropdown.Option(p.id, f"{p.display_name} ({p.patient_ref})") for p in patients]
    patient_dd.value = patient_id

    async def load_docs(*_):
        docs_dd.options = []
        docs_dd.value = None
        if not patient_dd.value:
            return
        try:
            patient = await s.api.get_patient(patient_dd.value)
        except ApiError as err:
            s.snack(err.user_message, "error")
            return
        docs_cache[:] = list(patient.documents)  # metadata only (title, type, origin) - never content
        docs = sorted(docs_cache, key=lambda d: (d.source != "PROVIDER_ISSUED", d.title))  # clinic-issued first
        docs_dd.options = [ft.dropdown.Option(d.id, d.title) for d in docs]
        if docs:
            docs_dd.value = docs[0].id
        update_preview()
        s.page.update()

    def expiry() -> str:
        try:
            h = max(1, min(24 * 366, int(hours.value or "72")))
        except ValueError:
            h = 72
        return (datetime.now(UTC) + timedelta(hours=h)).isoformat()

    def update_preview(*_):
        p = next((x for x in patients if x.id == patient_dd.value), None)
        docs_by_id = {d.id: d for d in docs_cache}
        doc = docs_by_id.get(docs_dd.value) if docs_dd.value else None
        preview.content = ui.card(
            ft.Column(
                [
                    ui.section("THE PATIENT WILL SEE"),
                    ui.info_row(
                        ft.Icons.PERSON,
                        "WHO",
                        f"{s.me.full_name} ({s.me.memberships[0]['organisation_name'] if s.me.memberships else ''})",
                    ),
                    ui.info_row(ft.Icons.PERSON_OUTLINE, "PATIENT", p.display_name if p else "-"),
                    ui.info_row(
                        ft.Icons.DESCRIPTION, "DOCUMENT", doc.title if doc else ("loading…" if not docs_dd.options else "-")
                    ),
                    ui.info_row(ft.Icons.VERIFIED_USER, "ORIGIN", doc.source_label if doc else "-"),
                    ui.info_row(ft.Icons.FLAG, "PURPOSE", C.PURPOSE_LABELS.get(purpose_dd.value or "", "-")),
                    ui.info_row(ft.Icons.SCHEDULE, "ACCESS UNTIL", _when(datetime.fromisoformat(expiry()))),
                ],
                spacing=4,
            ),
            bgcolor=C.WHITE,
            border_color=C.LINE,
            width=form_width,
        )

    patient_dd.on_select = lambda e: s.page.run_task(load_docs, e)
    docs_dd.on_select = lambda e: (update_preview(e), s.page.update())
    purpose_dd.on_select = lambda e: (update_preview(e), s.page.update())
    hours.on_change = lambda e: (update_preview(e), s.page.update())

    async def send(e):
        error_text.visible = False
        if not (patient_dd.value and docs_dd.value and purpose_dd.value):
            error_text.value = "Choose a patient, one document and a purpose."
            error_text.visible = True
            s.page.update()
            return
        async with s.busy(submit):
            try:
                await s.api.create_access_request(
                    patient_id=patient_dd.value, document_id=docs_dd.value, purpose=purpose_dd.value, requested_expiry=expiry()
                )
            except ApiError as err:
                error_text.value = err.user_message
                error_text.visible = True
                s.page.update()
                return
        s.mark_step("request")
        s.snack("Request sent. The patient now decides.", "success")
        await s.go("clinician_requests")

    submit.on_click = send
    update_preview()
    box.content = ft.Column(
        [patient_dd, docs_dd, purpose_dd, hours, preview, error_text, submit],
        spacing=12,
        scroll=ft.ScrollMode.AUTO,
    )
    s.page.update()
    await load_docs()


# --------------------------------------------------------------------------- requests


async def requests(s: Session, box: ft.Container) -> None:
    s.page_title.value = "My requests"
    mine = await s.api.list_access_requests()
    items = [ui.title(f"{len(mine)} request(s)")]
    for r in mine:
        who = f"{r.patient.display_name if r.patient else 'Patient'}"
        card = ui.card(
            ft.Column(
                [
                    ft.Row(
                        [
                            ui.text(r.document.title if r.document else "Document", size=15, weight=ft.FontWeight.W_600),
                            ui.status_badge(r.status.lower() if r.status != "APPROVED" else "active", r.status.title()),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    ),
                    ui.info_row(ft.Icons.PERSON, "PATIENT", who),
                    ui.info_row(ft.Icons.FLAG, "PURPOSE", _purpose(r.purpose)),
                    ui.info_row(ft.Icons.SCHEDULE, "ACCESS UNTIL", _when(r.requested_expiry)),
                    ui.info_row(ft.Icons.DESCRIPTION, "ORIGIN", r.document.source_label if r.document else "-"),
                ],
                spacing=4,
            )
        )
        if r.status == "APPROVED":
            verify_btn = ft.Button(
                "Verify a code for this request",
                icon=ft.Icons.QR_CODE_SCANNER,
                bgcolor=C.TEAL,
                color=C.WHITE,
                on_click=lambda e, rid=r.id: s.page.run_task(s.go, "clinician_verify"),
            )
            card.content.controls.append(verify_btn)
        items.append(card)
    if not mine:
        items.append(ui.empty_state(ft.Icons.SEND, "No requests yet", "Request one document from a linked patient."))
    box.content = ft.Column(items, spacing=10, scroll=ft.ScrollMode.AUTO)
    s.page.update()


# --------------------------------------------------------------------------- verify


async def verify(s: Session, box: ft.Container) -> None:
    s.page_title.value = "Verify a code"
    token = ui.field(
        "Paste the verification token", multiline=True, hint="The patient shows a QR code; its token is shown below the code."
    )
    paste_btn = ft.Button("Paste from clipboard", icon=ft.Icons.CONTENT_PASTE, bgcolor=C.TEAL_LIGHT, color=C.TEAL)
    check = ui.primary_button("Check permission", None, icon=ft.Icons.FACT_CHECK)
    error_text = ft.Text("", color=C.RED, size=13, visible=False)

    async def do_paste(e):
        try:
            value = await s.clipboard.get()
            if value:
                token.value = value.strip()
                s.page.update()
        except Exception:
            s.snack("Could not read the clipboard. Paste the token with Ctrl+V.", "warn")

    async def do_check(e=None):
        error_text.visible = False
        value = (token.value or "").strip()
        if len(value) < 16:
            error_text.value = "Paste the complete token from the patient's screen."
            error_text.visible = True
            s.page.update()
            return
        box.content = ft.Column(
            [ui.loading("Checking the current permission…")], horizontal_alignment=ft.CrossAxisAlignment.CENTER
        )
        s.page.update()
        try:
            response = await s.api.verify(value)
        except ApiError as err:
            if err.status == 503:
                response = VerifyResponse(result="UNKNOWN", reason="SERVICE_UNAVAILABLE")
            else:
                box.content = ui.error_state(err.user_message, on_retry=lambda _: s.page.run_task(s.go, "clinician_verify"))
                s.page.update()
                return
        await s.go("clinician_result", response=response)

    paste_btn.on_click = do_paste
    check.on_click = do_check
    token.on_submit = do_check
    box.content = ft.Column(
        [
            ui.card(
                ft.Row(
                    [
                        ft.Icon(ft.Icons.INFO, color=C.TEAL),
                        ui.text(
                            "Ask the patient to open Permissions and show the verification code. Every check re-reads the current permission: revoked or expired access is refused, even if the code is still fresh.",
                            size=13,
                        ),
                    ],
                    spacing=10,
                ),
                bgcolor=C.TEAL_LIGHT,
                border_color=None,
            ),
            token,
            ui.button_row(paste_btn, check, sm=6),
            error_text,
        ],
        spacing=12,
        scroll=ft.ScrollMode.AUTO,
    )
    s.page.update()


async def result(s: Session, box: ft.Container) -> None:
    response: VerifyResponse = s.params.get("response")
    s.page_title.value = "Verification result"
    if response is None:
        await s.go("clinician_verify")
        return
    from athenop_shared.enums import REASON_MESSAGES

    reason = REASON_MESSAGES.get(response.reason, response.reason.replace("_", " ").title())
    items: list[ft.Control] = []
    if response.verified:
        s.mark_step("verify")
        items.append(ui.result_banner("VERIFIED", "Verified - permission is valid", reason))
        d = response.document
        items.append(
            ui.card(
                ft.Column(
                    [
                        ui.section("THE ONE ITEM YOU MAY SEE"),
                        ui.text(d.title, size=17, weight=ft.FontWeight.W_600),
                        ui.text(
                            f"{C.DOC_TYPE_LABELS.get(d.doc_type, d.doc_type)} · {d.source_label}"
                            + (f" · {d.issuer_organisation.name}" if d.issuer_organisation else ""),
                            size=13,
                            color=C.MUTED,
                        ),
                        ui.info_row(ft.Icons.FINGERPRINT, "INTEGRITY", "Checksum matches the stored SHA-256"),
                        ui.info_row(ft.Icons.SCHEDULE, "PERMISSION UNTIL", _when(response.grant_expires_at)),
                        ft.Row([ui.source_badge(d.source)], spacing=8),
                        ui.button_row(
                            ft.Button(
                                "Download permitted document",
                                icon=ft.Icons.FILE_DOWNLOAD,
                                bgcolor=C.TEAL,
                                color=C.WHITE,
                                on_click=lambda e: s.page.run_task(download, e, d.id, d.title),
                            ),
                            ft.TextButton(
                                "Copy checksum",
                                icon=ft.Icons.CONTENT_COPY,
                                on_click=lambda e: (s.clipboard.set(d.sha256), s.snack("SHA-256 copied", "info")),
                            ),
                            sm=6,
                        ),
                        ui.text(
                            "A checksum proves the file is unchanged since upload. It is not a digital signature and says nothing about who wrote it.",
                            size=11,
                            color=C.MUTED,
                            italic=True,
                        ),
                    ],
                    spacing=8,
                )
            )
        )
    else:
        items.append(
            ui.result_banner(
                response.result,
                {"DENIED": "Denied - nothing is shown", "UNKNOWN": "Unknown - try again"}.get(response.result, "Unknown"),
                reason,
            )
        )
        items.append(
            ui.card(
                ui.text(
                    "No protected content was returned."
                    if response.result == "DENIED"
                    else "The service could not decide. The screen never shows 'verified' unless the server answer is exactly VERIFIED.",
                    size=13,
                    color=C.MUTED,
                ),
                bgcolor=C.PAPER,
                border_color=None,
            )
        )
    if s.cfg.demo_mode:
        items.append(
            ui.card(
                ui.text(
                    "Demo: now use 'Switch role' to continue as the patient, revoke the permission, and verify again - the result must be DENIED.",
                    size=13,
                    color=C.TEAL,
                ),
                bgcolor=C.TEAL_LIGHT,
                border_color=None,
            )
        )
    items.append(
        ft.TextButton(
            "Check another code", icon=ft.Icons.QR_CODE_SCANNER, on_click=lambda e: s.page.run_task(s.go, "clinician_verify")
        )
    )
    box.content = ft.Column(items, spacing=12, scroll=ft.ScrollMode.AUTO)
    s.page.update()


async def download(s: Session, document_id: str, title: str) -> None:
    try:
        content, headers = await s.api.download_document(f"/api/documents/{document_id}/content")
    except ApiError as err:
        s.snack(err.user_message, "error")
        return
    filename = "".join(ch for ch in title if ch.isalnum() or ch in " _-").strip()[:60] + ".pdf"
    s.file_picker.save_file(dialog_title="Save permitted document", file_name=filename, src_bytes=content)
    s.snack("The document was delivered after a fresh permission check.", "success")
