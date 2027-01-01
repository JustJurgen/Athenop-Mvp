"""Clinician screens: home, patients, new request, own requests, verify (paste token), result."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import flet as ft
from athenop_shared.enums import Purpose
from athenop_shared.models import VerifyResponse
from athenop_shared.rules import ApiError

from .. import components as ui
from .. import config as C
from ..i18n import S
from ..state import Session
from .patient import _doctype, _purpose, _request_badge


async def home(s: Session, box: ft.Container) -> None:
    t = s.t
    org = next((m for m in s.me.memberships if m.get("is_active")), None)
    patients = await s.api.list_patients()
    requests = await s.api.list_access_requests()
    approved = [r for r in requests if r.status == "APPROVED"]
    items = [
        ui.full_width(
            ui.card(
                ft.Column(
                    [
                        ui.text(t("clinician.signed_in_at"), size=11, color=C.MUTED),
                        ui.text(org["organisation_name"] if org else "-", size=16, weight=ft.FontWeight.W_600),
                        ui.text(t("clinician.signed_in_note"), size=12, color=C.MUTED),
                    ],
                    spacing=2,
                ),
                bgcolor=C.TEAL_LIGHT,
                border_color=None,
            )
        ),
        ft.Row(
            [ui.title(t("clinician.linked_patients")), ui.status_badge("info", str(len(patients)))],
            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
        ),
        *([_patient_row(s, p) for p in patients] or [ui.empty_state(ft.Icons.PERSON, t("clinician.no_patients"))]),
        ui.divider(),
        ui.title(t("clinician.quick_actions")),
        _action_row(
            s, ft.Icons.SEND, t("clinician.action.request"), t("clinician.action.request_s"), "clinician_new_request"
        ),
        _action_row(
            s,
            ft.Icons.QR_CODE_SCANNER,
            t("clinician.action.verify"),
            t("clinician.action.verify_s"),
            "clinician_verify",
        ),
        _action_row(
            s,
            ft.Icons.LIST,
            t("clinician.action.requests"),
            t("clinician.action.requests_s", total=len(requests), approved=len(approved)),
            "clinician_requests",
        ),
    ]
    if s.cfg.demo_mode:
        items += [ui.divider(), _clinician_guide(s)]
    box.content = ft.Column(items, spacing=10, scroll=ft.ScrollMode.AUTO)
    s.page.update()


def _clinician_guide(s: Session) -> ft.Control:
    return ui.card(
        ft.Column([ui.section(s.t("demo.script_short")), ui.text(s.t("demo.clinician_hint"), size=13)], spacing=4),
        bgcolor=C.TEAL_LIGHT,
        border_color=None,
    )


def _patient_row(s: Session, p) -> ft.Control:
    t = s.t

    async def open(e):
        await s.go("clinician_new_request", patient_id=p.id)

    caption = t("clinician.ref", ref=p.patient_ref) + (
        f" · {t('clinician.clinic_ref', ref=p.clinic_patient_ref)}" if p.clinic_patient_ref else ""
    )
    button = ft.Button(
        t("clinician.request_document"),
        icon=ft.Icons.SEND,
        bgcolor=C.SOFT_MINT,
        color=C.NAVY,
        on_click=lambda e: s.page.run_task(open, e),
    )
    icon = ft.Icon(ft.Icons.PERSON, color=C.TEAL, size=24)
    who = ft.Column(
        [
            ui.text(p.display_name, size=14, weight=ft.FontWeight.W_600),
            ui.text(caption, size=12, color=C.MUTED),
        ],
        spacing=2,
        expand=True,
    )
    if s.page_width() < 600:  # a phone: the name and reference get the full width, the button goes underneath
        return ui.card(ft.Column([ft.Row([icon, who], spacing=12), ft.Row([_full_width(button)])], spacing=12))
    return ui.card(ft.Row([icon, who, button], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER))


def _full_width(control: ft.Control) -> ft.Control:
    """Stretch one control to the full width of its row (Flet 1.x has no MainAxisAlignment.STRETCH)."""
    control.expand = True
    return control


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
    t = s.t
    patients = await s.api.list_patients()
    patient_id = s.params.get("patient_id") or (patients[0].id if patients else None)

    form_width = s.content_width(560)
    input_style = {"border": ft.OutlineInputBorder(), "filled": True, "bgcolor": C.WHITE, "width": form_width}
    patient_dd = ft.Dropdown(label=t("clinician.patient"), **input_style)
    docs_dd = ft.Dropdown(label=t("clinician.document_one"), **input_style)
    docs_cache: list = []
    purpose_dd = ft.Dropdown(
        label=t("patient.purpose").title(),
        value=str(Purpose.TREATMENT),
        options=[ft.dropdown.Option(str(p), _purpose(t, str(p))) for p in Purpose],
        **input_style,
    )
    hours = ft.TextField(
        label=t("clinician.hours"),
        value="72",
        keyboard_type=ft.KeyboardType.NUMBER,
        border=ft.OutlineInputBorder(),
        filled=True,
        bgcolor=C.WHITE,
        width=min(240, form_width),
    )
    error_text = ft.Text("", color=C.RED, size=13, visible=False)
    submit = ui.primary_button(t("clinician.send"), None, icon=ft.Icons.SEND)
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
            s.snack(s.error_message(err), "error")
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
        document_text = doc.title if doc else (t("common.loading_dots") if not docs_dd.options else "-")
        preview.content = ui.card(
            ft.Column(
                [
                    ui.section(t("clinician.preview")),
                    ui.info_row(
                        ft.Icons.PERSON,
                        t("patient.who"),
                        f"{s.me.full_name} ({s.me.memberships[0]['organisation_name'] if s.me.memberships else ''})",
                    ),
                    ui.info_row(ft.Icons.PERSON_OUTLINE, t("clinician.patient"), p.display_name if p else "-"),
                    ui.info_row(ft.Icons.DESCRIPTION, t("common.document"), document_text),
                    ui.info_row(ft.Icons.VERIFIED_USER, t("patient.origin"), ui.source_text(t, doc)),
                    ui.info_row(ft.Icons.FLAG, t("patient.purpose"), _purpose(t, purpose_dd.value or "")),
                    ui.info_row(
                        ft.Icons.SCHEDULE, t("patient.access_until"), ui.when(t, datetime.fromisoformat(expiry()))
                    ),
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
            error_text.value = t("clinician.choose_error")
            error_text.visible = True
            s.page.update()
            return
        async with s.busy(submit):
            try:
                await s.api.create_access_request(
                    patient_id=patient_dd.value,
                    document_id=docs_dd.value,
                    purpose=purpose_dd.value,
                    requested_expiry=expiry(),
                )
            except ApiError as err:
                error_text.value = s.error_message(err)
                error_text.visible = True
                s.page.update()
                return
        s.mark_step("request")
        s.snack(t("clinician.sent_snack"), "success")
        await s.go("clinician_requests")

    submit.on_click = send
    update_preview()
    box.content = ft.Column(
        [ui.title(t("clinician.action.request")), patient_dd, docs_dd, purpose_dd, hours, preview, error_text, submit],
        spacing=12,
        scroll=ft.ScrollMode.AUTO,
    )
    s.page.update()
    await load_docs()


# --------------------------------------------------------------------------- requests


async def requests(s: Session, box: ft.Container) -> None:
    t = s.t
    mine = await s.api.list_access_requests()
    items = [ui.title(t("clinician.requests_count", n=len(mine)))]
    for r in mine:
        who = r.patient.display_name if r.patient else t("clinician.patient")
        card = ui.card(
            ft.Column(
                [
                    ft.Row(
                        [
                            ui.text(
                                r.document.title if r.document else t("common.document"),
                                size=15,
                                weight=ft.FontWeight.W_600,
                            ),
                            _request_badge(t, r.status),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    ),
                    ui.info_row(ft.Icons.PERSON, t("clinician.patient"), who),
                    ui.info_row(ft.Icons.FLAG, t("patient.purpose"), _purpose(t, r.purpose)),
                    ui.info_row(ft.Icons.SCHEDULE, t("patient.access_until"), ui.when(t, r.requested_expiry)),
                    ui.info_row(ft.Icons.DESCRIPTION, t("patient.origin"), ui.source_text(t, r.document)),
                ],
                spacing=4,
            )
        )
        if r.status == "APPROVED":
            card.content.controls.append(
                ui.primary_button(
                    t("clinician.verify_for_request"),
                    lambda e: s.page.run_task(s.go, "clinician_verify"),
                    icon=ft.Icons.QR_CODE_SCANNER,
                )
            )
        items.append(card)
    if not mine:
        items.append(ui.empty_state(ft.Icons.SEND, t("clinician.no_requests"), t("clinician.no_requests_hint")))
    box.content = ft.Column(items, spacing=10, scroll=ft.ScrollMode.AUTO)
    s.page.update()


# --------------------------------------------------------------------------- verify


async def verify(s: Session, box: ft.Container) -> None:
    t = s.t
    token = ui.field(t("clinician.token_field"), multiline=True, hint=t("clinician.token_hint"))
    paste_btn = ui.secondary_button(t("clinician.paste"), None, icon=ft.Icons.CONTENT_PASTE)
    scan_btn = ui.secondary_button(t("clinician.scan_photo"), None, icon=ft.Icons.QR_CODE_SCANNER)
    check = ui.primary_button(t("clinician.check"), None, icon=ft.Icons.FACT_CHECK)
    error_text = ft.Text("", color=C.RED, size=13, visible=False)

    async def do_scan(e):
        """Read the code from a photo: a screenshot or a picture of the patient's phone."""
        try:
            picked = await s.file_picker.pick_files(
                dialog_title=t("clinician.scan_photo"),
                allowed_extensions=["png", "jpg", "jpeg", "webp", "bmp"],
                with_data=True,
            )
        except Exception:  # noqa: BLE001 - no file picker on this device or in this browser
            s.snack(t("clinician.scan_error"), "warn")
            return
        files = (picked.files if picked is not None and not isinstance(picked, list) else picked) or []
        if not files:
            return  # the visitor changed their mind
        photo = files[0]
        if not getattr(photo, "bytes", None):
            s.snack(t("clinician.scan_error"), "warn")
            return
        try:
            found, code = await s.api.decode_qr_photo(photo.name or "photo.jpg", photo.bytes)
        except ApiError as err:
            s.snack(s.error_message(err), "error")
            return
        if found and code:
            token.value, error_text.visible = code, False
            s.snack(t("clinician.scan_found"), "success")
        else:
            s.snack(t("clinician.scan_not_found"), "warn")
        s.page.update()

    async def do_paste(e):
        try:
            value = await s.clipboard.get()
            if value:
                token.value = value.strip()
                s.page.update()
        except Exception:  # noqa: BLE001 - browsers refuse the clipboard in several ways; the visitor can still paste
            s.snack(t("clinician.clipboard_error"), "warn")

    async def do_check(e=None):
        error_text.visible = False
        value = (token.value or "").strip()
        if len(value) < 16:
            error_text.value = t("clinician.token_incomplete")
            error_text.visible = True
            s.page.update()
            return
        box.content = ft.Column(
            [ui.loading(t, t("clinician.checking"))], horizontal_alignment=ft.CrossAxisAlignment.CENTER
        )
        s.page.update()
        try:
            response = await s.api.verify(value)
        except ApiError as err:
            if err.status == 503:
                response = VerifyResponse(result="UNKNOWN", reason="SERVICE_UNAVAILABLE")
            else:
                box.content = ui.error_state(
                    t, s.error_message(err), on_retry=lambda _: s.page.run_task(s.go, "clinician_verify")
                )
                s.page.update()
                return
        await s.go("clinician_result", response=response)

    paste_btn.on_click = do_paste
    scan_btn.on_click = do_scan
    check.on_click = do_check
    token.on_submit = do_check
    box.content = ft.Column(
        [
            ui.card(
                ft.Row(
                    [ft.Icon(ft.Icons.INFO, color=C.TEAL), ui.text(t("clinician.verify_note"), size=13, expand=True)],
                    spacing=10,
                ),
                bgcolor=C.TEAL_LIGHT,
                border_color=None,
            ),
            token,
            ui.button_row(scan_btn, paste_btn, check, sm=4),
            ui.text(t("clinician.scan_note"), size=11, color=C.MUTED, italic=True),
            error_text,
        ],
        spacing=12,
        scroll=ft.ScrollMode.AUTO,
    )
    s.page.update()


async def result(s: Session, box: ft.Container) -> None:
    t = s.t
    response: VerifyResponse = s.params.get("response")
    if response is None:
        await s.go("clinician_verify")
        return
    reason_key = f"reason.{response.reason}"
    reason = t(reason_key) if reason_key in S else response.reason.replace("_", " ").title()
    items: list[ft.Control] = []
    if response.verified:
        s.mark_step("verify")
        items.append(ui.result_banner("VERIFIED", t("clinician.verified_heading"), reason))
        d = response.document
        origin = (
            _doctype(t, d.doc_type)
            + " · "
            + ui.source_text(t, d)
            + (f" · {d.issuer_organisation.name}" if d.issuer_organisation else "")
        )
        items.append(
            ui.card(
                ft.Column(
                    [
                        ui.section(t("clinician.one_item")),
                        ui.text(d.title, size=17, weight=ft.FontWeight.W_600),
                        ui.text(origin, size=13, color=C.MUTED),
                        ui.info_row(ft.Icons.FINGERPRINT, t("clinician.integrity"), t("clinician.integrity_ok")),
                        _signature_row(t, response),
                        ui.info_row(
                            ft.Icons.SCHEDULE, t("clinician.permission_until"), ui.when(t, response.grant_expires_at)
                        ),
                        ft.Row([ui.source_badge(t, d.source)], spacing=8),
                        ui.button_row(
                            ui.primary_button(
                                t("clinician.download"),
                                lambda e: s.page.run_task(download, s, d.id, d.title),
                                icon=ft.Icons.FILE_DOWNLOAD,
                            ),
                            ft.TextButton(
                                t("clinician.copy_checksum"),
                                icon=ft.Icons.CONTENT_COPY,
                                on_click=lambda e, sha=d.sha256: s.page.run_task(_copy_checksum, s, sha),
                            ),
                            ft.TextButton(
                                t("clinician.signature_receipt"),
                                icon=ft.Icons.VERIFIED,
                                on_click=lambda e, document_id=d.id: s.page.run_task(
                                    _save_receipt, s, document_id, d.title
                                ),
                            ),
                            sm=4,
                        ),
                        ui.text(t("clinician.checksum_note"), size=11, color=C.MUTED, italic=True),
                        ui.text(t("clinician.signature_note"), size=11, color=C.MUTED, italic=True),
                    ],
                    spacing=8,
                )
            )
        )
    else:
        heading = {"DENIED": "clinician.denied_heading", "UNKNOWN": "clinician.unknown_heading"}.get(
            response.result, "clinician.unknown_heading"
        )
        items.append(ui.result_banner(response.result, t(heading), reason))
        items.append(
            ui.card(
                ui.text(
                    t("clinician.no_content") if response.result == "DENIED" else t("clinician.unknown_note"),
                    size=13,
                    color=C.MUTED,
                ),
                bgcolor=C.PAPER,
                border_color=None,
            )
        )
    if s.cfg.demo_mode:
        items.append(
            ui.card(ui.text(t("demo.result_hint"), size=13, color=C.TEAL), bgcolor=C.TEAL_LIGHT, border_color=None)
        )
    items.append(
        ft.TextButton(
            t("clinician.check_another"),
            icon=ft.Icons.QR_CODE_SCANNER,
            on_click=lambda e: s.page.run_task(s.go, "clinician_verify"),
        )
    )
    box.content = ft.Column(items, spacing=12, scroll=ft.ScrollMode.AUTO)
    s.page.update()


async def _copy_checksum(s: Session, sha: str) -> None:
    await s.copy_text(sha, "clinician.checksum_copied")


async def download(s: Session, document_id: str, title: str) -> None:
    try:
        content, _headers = await s.api.download_document(f"/api/documents/{document_id}/content")
    except ApiError as err:
        s.snack(s.error_message(err), "error")
        return
    filename = "".join(ch for ch in title if ch.isalnum() or ch in " _-").strip()[:60] + ".pdf"
    s.file_picker.save_file(dialog_title=s.t("clinician.save_dialog"), file_name=filename, src_bytes=content)
    s.snack(s.t("clinician.downloaded_snack"), "success")


def _signature_row(t, response) -> ft.Row:
    """What the signature proves about this document, in words (never only a colour)."""
    status = response.signature_status or "unsigned"
    if status == "valid":
        icon, color = ft.Icons.VERIFIED_USER, C.GREEN
        value = t("clinician.signature_valid", signer=response.signed_by or "", when=ui.when(t, response.signed_at))
    elif status == "invalid":
        icon, color = ft.Icons.GPP_BAD, C.RED
        value = t("clinician.signature_invalid")
    else:
        icon, color = ft.Icons.VERIFIED_USER, C.MUTED
        value = t("clinician.signature_unsigned")
    return ui.info_row(icon, t("clinician.signature"), value, value_color=color)


async def _save_receipt(s: Session, document_id: str, title: str) -> None:
    """The signature receipt: a small JSON file that proves the signature without the server."""
    try:
        receipt = await s.api.document_signature(document_id)
    except ApiError as err:
        s.snack(s.error_message(err), "error")
        return
    import json

    filename = "".join(ch for ch in title if ch.isalnum() or ch in " _-").strip()[:60] + ".signature.json"
    s.file_picker.save_file(
        dialog_title=s.t("clinician.signature_receipt"),
        file_name=filename,
        src_bytes=json.dumps(receipt, indent=1, ensure_ascii=False).encode("utf-8"),
    )
    s.snack(s.t("clinician.signature_receipt_saved"), "info")
