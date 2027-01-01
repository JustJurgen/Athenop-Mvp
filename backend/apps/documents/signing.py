"""Ed25519 signatures over document checksums.

Every document is signed when it is stored. The signature covers the document's id, its SHA-256
checksum, the patient it belongs to, who stored it and when. Checking the signature afterwards proves
two things that a checksum alone cannot: that the bytes are the ones that were stored, and that they
were stored under that account (a clinic's key, or the platform key for a patient's own upload).

Keys: one key pair per organisation and one for the platform, created on first use. The private key
is a file in private storage (mode 0600) that is never served and never placed in the database; only
the public key is stored, so anyone can verify with the receipt or the public-key endpoint.

This is a technical signature (RFC 8032). It is not a qualified electronic signature (eIDAS) and
does not establish the identity of the person behind the account beyond the sign-in.
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import json
import os
import uuid
from datetime import UTC
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import Document, SigningKey

ALGORITHM = "Ed25519"


def fingerprint_of(public_key: bytes) -> str:
    return hashlib.sha256(public_key).hexdigest()[:32]


def _private_key_path(key_id: uuid.UUID) -> Path:
    return Path(settings.PRIVATE_STORAGE_ROOT) / "keys" / f"{key_id}.bin"


def _load_private_key(key: SigningKey) -> Ed25519PrivateKey | None:
    try:
        raw = _private_key_path(key.id).read_bytes()
    except OSError:
        return None
    try:
        return serialization.load_der_private_key(raw, password=None)
    except (ValueError, TypeError):
        return None


def _store_private_key(key_id: uuid.UUID, private_key: Ed25519PrivateKey) -> None:
    path = _private_key_path(key_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    der = private_key.private_bytes(
        serialization.Encoding.DER,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(der)


def get_or_create_key(*, organisation=None) -> tuple[SigningKey, Ed25519PrivateKey]:
    """The organisation's signing key (or the platform key when `organisation` is None).

    A key whose private half is gone from storage (a moved installation without its private folder) cannot
    sign anymore; a new key pair is then created and the old one is kept, because earlier signatures
    still name it.
    """
    existing = SigningKey.objects.filter(organisation=organisation).order_by("-created_at").first()
    if existing is not None:
        private_key = _load_private_key(existing)
        if private_key is not None:
            return existing, private_key
    private_key = Ed25519PrivateKey.generate()
    public_bytes = private_key.public_key().public_bytes_raw()
    with transaction.atomic():
        key = SigningKey.objects.create(
            organisation=organisation,
            public_key=base64.b64encode(public_bytes).decode("ascii"),
            fingerprint=fingerprint_of(public_bytes),
        )
        _store_private_key(key.id, private_key)
    return key, private_key


def signing_payload(*, document_id, sha256, patient_id, source, issuer_organisation_id, issuer_id, signed_at) -> bytes:
    """The exact bytes that are signed and verified. Field order is fixed; ids are lower-case strings."""
    payload = {
        "algorithm": ALGORITHM,
        "document_id": str(document_id),
        "sha256": sha256.lower(),
        "patient_id": str(patient_id),
        "source": str(source),
        "issuer_organisation_id": str(issuer_organisation_id) if issuer_organisation_id else "",
        "issuer_id": str(issuer_id),
        "signed_at": signed_at.astimezone(UTC).isoformat(),  # one form, whatever the server's time zone
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def document_payload(document: Document) -> bytes:
    return signing_payload(
        document_id=document.id,
        sha256=document.sha256,
        patient_id=document.patient_id,
        source=document.source,
        issuer_organisation_id=document.issuer_organisation_id,
        issuer_id=document.issuer_id,
        signed_at=document.signed_at,
    )


def sign_document(document: Document) -> Document:
    """Sign a freshly stored document (in the caller's transaction). Idempotent for signed documents."""
    if document.signing_key_id is not None:
        return document
    key, private_key = get_or_create_key(organisation=document.issuer_organisation)
    document.signed_at = timezone.now()
    signature = base64.b64encode(private_key.sign(document_payload(document))).decode("ascii")
    document.signing_key = key
    document.signature = signature
    Document.objects.filter(pk=document.pk).update(signed_at=document.signed_at, signing_key=key, signature=signature)
    return document


def signature_status(document: Document) -> str:
    """One of: valid, invalid, unsigned."""
    if document.signing_key_id is None or not document.signature or document.signed_at is None:
        return "unsigned"
    try:
        public_bytes = base64.b64decode(document.signing_key.public_key, validate=True)
        Ed25519PublicKey.from_public_bytes(public_bytes).verify(
            base64.b64decode(document.signature, validate=True), document_payload(document)
        )
    except (InvalidSignature, ValueError, TypeError):
        return "invalid"
    return "valid"


def signer_name(document: Document) -> str:
    """Who signed: the clinic, or "AthenOp" for a patient's own upload."""
    if document.signing_key_id is None:
        return ""
    if document.signing_key.organisation_id:
        return document.signing_key.organisation.name
    return "AthenOp"


def receipt_for(document: Document) -> dict:
    """Everything needed to check one document's signature without this server
    (scripts/verify_document_signature.py)."""
    key = document.signing_key
    return {
        "format": "athenop-document-signature/1",
        "algorithm": ALGORITHM,
        "document": {
            "id": str(document.id),
            "sha256": document.sha256,
            "patient_id": str(document.patient_id),
            "source": str(document.source),
            "issuer_organisation_id": str(document.issuer_organisation_id or ""),
            "issuer_id": str(document.issuer_id),
            "signed_at": document.signed_at.isoformat() if document.signed_at else None,
        },
        "signature": document.signature,
        "public_key": key.public_key if key else "",
        "key_fingerprint": key.fingerprint if key else "",
        "signer": signer_name(document),
        "status": signature_status(document),
    }


def delete_all_keys() -> None:
    """Demo reset only: remove every key pair (the rows and the private files). Signatures that named them
    are gone with their documents."""
    for key in SigningKey.objects.all():
        with contextlib.suppress(OSError):
            _private_key_path(key.id).unlink()
    SigningKey.objects.all().delete()
