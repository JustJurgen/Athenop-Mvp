"""Document services: store a file privately with its checksum, and deliver it only after a live check."""

from __future__ import annotations

import hashlib
import re
from datetime import date

from apps.audit.services import record
from apps.website.exceptions import ApiError
from athenop_shared.enums import DocType, DocumentSource, ErrorCode, EventType, Outcome, ReasonCode
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework import status

from .models import Document, delete_file_for, new_storage_key, storage_path_for
from .signing import ALGORITHM, sign_document, signature_status

ALLOWED_MIME = {"application/pdf": ".pdf", "image/png": ".png", "image/jpeg": ".jpg", "text/plain": ".txt"}
_MAGIC = ((b"%PDF-", "application/pdf"), (b"\x89PNG\r\n\x1a\n", "image/png"), (b"\xff\xd8\xff", "image/jpeg"))


def detect_mime(head: bytes, declared: str | None) -> str | None:
    """Trust bytes over headers. Plain text only when it decodes and has no NUL bytes."""
    for magic, mime in _MAGIC:
        if head.startswith(magic):
            return mime
    if b"\x00" not in head:
        try:
            head.decode("utf-8")
            return "text/plain"
        except UnicodeDecodeError:
            return None
    return None


def _clean_name(title: str) -> str:
    return re.sub(r"[^A-Za-z0-9 _.\-]", "", title).strip()[:80] or "document"


@transaction.atomic
def store_document(
    *, actor, patient, file, title: str, doc_type: str, issued_on: date | None, organisation=None, client_ip=None
) -> Document:
    # 1. Who is acting decides the source - never the request body (T24).
    if organisation is not None and actor.active_membership(organisation.pk) is not None and organisation.is_active:
        source = DocumentSource.PROVIDER_ISSUED
        issuer_organisation = organisation
    elif actor.patient_profile_or_none() is not None and actor.patient_profile_or_none().pk == patient.pk:
        source = DocumentSource.PATIENT_UPLOADED
        issuer_organisation = None
    else:
        raise ApiError(ErrorCode.FORBIDDEN)

    try:
        doc_type_enum = DocType(doc_type)
    except ValueError as exc:
        raise ApiError(ErrorCode.VALIDATION_ERROR, message="Unknown document type.") from exc

    # 2. Read once (bounded), hash, sniff the type.
    chunks, total, hasher = [], 0, hashlib.sha256()
    while True:
        chunk = file.read(1024 * 256)
        if not chunk:
            break
        total += len(chunk)
        if total > settings.MAX_UPLOAD_BYTES:
            raise ApiError(ErrorCode.UNSUPPORTED_FILE)
        hasher.update(chunk)
        chunks.append(chunk)
    content = b"".join(chunks)
    if not content:
        raise ApiError(ErrorCode.UNSUPPORTED_FILE)
    mime = detect_mime(content[:16], getattr(file, "content_type", None))
    if mime not in ALLOWED_MIME:
        raise ApiError(ErrorCode.UNSUPPORTED_FILE)

    # 3. Write privately (opaque key; original filename is not kept), then insert metadata.
    storage_key = new_storage_key()
    path = storage_path_for(storage_key)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(content)
    tmp.replace(path)
    try:
        document = Document.objects.create(
            patient=patient,
            issuer=actor,
            issuer_organisation=issuer_organisation,
            source=str(source),
            title=title.strip()[:120],
            doc_type=str(doc_type_enum),
            storage_key=storage_key,
            sha256=hasher.hexdigest(),
            size_bytes=total,
            mime_type=mime,
            issued_on=issued_on,
        )
    except Exception:
        delete_file_for(storage_key)
        raise
    try:
        sign_document(document)  # a document is never stored without its signature
    except Exception:
        delete_file_for(storage_key)
        document.delete()
        raise
    record(
        EventType.DOCUMENT_UPLOADED,
        actor=actor,
        patient=patient,
        organisation=issuer_organisation,
        target=document,
        client_ip=client_ip,
    )
    return document


def acting_organisation(user, document: Document):
    """Whose clinic does an event belong to? The issuing clinic, else the clinic the staff member acts from."""
    if document.issuer_organisation_id:
        return document.issuer_organisation
    membership = user.memberships.filter(is_active=True).select_related("organisation").first()
    return membership.organisation if membership else None


def document_filename(document: Document) -> str:
    return _clean_name(document.title) + ALLOWED_MIME.get(document.mime_type, ".bin")


def deliver_content(*, user, document, client_ip=None):
    """Authorise again, check integrity again, then return bytes. Audited on success and on denial."""
    from apps.consent.policies import currently_valid_grant

    now = timezone.now()
    owner = user.patient_profile_or_none()
    allowed = owner is not None and owner.pk == document.patient_id
    grant = None
    if not allowed:
        grant = currently_valid_grant(user=user, document=document, now=now)
        allowed = grant is not None
    if not allowed:
        record(
            EventType.DOCUMENT_CONTENT_READ,
            actor=user,
            patient=document.patient,
            organisation=acting_organisation(user, document),
            target=document,
            outcome=Outcome.DENIED,
            reason=ReasonCode.NO_VALID_GRANT,
            client_ip=client_ip,
            occurred_at=now,
        )
        raise ApiError(ErrorCode.NOT_FOUND, status.HTTP_404_NOT_FOUND)
    if not document.verify_integrity():
        record(
            EventType.DOCUMENT_CONTENT_READ,
            actor=user,
            patient=document.patient,
            target=document,
            outcome=Outcome.DENIED,
            reason=ReasonCode.INTEGRITY_FAILED,
            client_ip=client_ip,
            occurred_at=now,
        )
        raise ApiError(ErrorCode.DOCUMENT_INTEGRITY_FAILED, status.HTTP_409_CONFLICT)
    if signature_status(document) == "invalid":
        record(
            EventType.DOCUMENT_CONTENT_READ,
            actor=user,
            patient=document.patient,
            target=document,
            outcome=Outcome.DENIED,
            reason=ReasonCode.SIGNATURE_INVALID,
            detail="Signature does not verify",
            client_ip=client_ip,
            occurred_at=now,
        )
        raise ApiError(ErrorCode.DOCUMENT_INTEGRITY_FAILED, status.HTTP_409_CONFLICT)
    record(
        EventType.DOCUMENT_CONTENT_READ,
        actor=user,
        patient=document.patient,
        organisation=document.issuer_organisation,
        target=document,
        client_ip=client_ip,
        occurred_at=now,
    )
    return document.read_bytes(), {
        "Content-Type": document.mime_type,
        "Content-Disposition": f'attachment; filename="{document_filename(document)}"',
        "Cache-Control": "no-store, private",
        "X-Content-Type-Options": "nosniff",
        "Pragma": "no-cache",
        "X-Content-SHA256": document.sha256,
        "X-Content-Signature-Status": signature_status(document),
        "X-Content-Signature": document.signature,
        "X-Content-Signing-Key": document.signing_key.fingerprint if document.signing_key_id else "",
        "X-Content-Signature-Alg": ALGORITHM,
    }
