"""Document metadata. File bytes live in private storage, never in PostgreSQL and never public."""

import hashlib
import uuid
from pathlib import Path

from athenop_shared.enums import DocType, DocumentSource
from django.conf import settings
from django.db import models


def storage_path_for(storage_key: str) -> Path:
    """Private, opaque path: <root>/<first 2 hex>/<key>. Never under /media or /static."""
    return Path(settings.PRIVATE_STORAGE_ROOT) / storage_key[:2] / storage_key


class Document(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    patient = models.ForeignKey("patients.PatientProfile", on_delete=models.PROTECT, related_name="documents")
    issuer = models.ForeignKey("accounts.User", on_delete=models.PROTECT, related_name="issued_documents")
    issuer_organisation = models.ForeignKey(
        "organisations.Organisation", null=True, blank=True, on_delete=models.PROTECT, related_name="issued_documents"
    )
    source = models.CharField(max_length=20, choices=[(s.value, s.name) for s in DocumentSource])
    title = models.CharField(max_length=120)
    doc_type = models.CharField(max_length=30, choices=[(d.value, d.name) for d in DocType])
    storage_key = models.CharField(max_length=64, unique=True)
    sha256 = models.CharField(max_length=64)
    size_bytes = models.PositiveBigIntegerField()
    mime_type = models.CharField(max_length=80, default="application/pdf")
    issued_on = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["patient", "doc_type"])]
        constraints = [
            models.CheckConstraint(
                name="doc_provider_issued_requires_organisation",
                condition=models.Q(source="PROVIDER_ISSUED", issuer_organisation__isnull=False)
                | models.Q(source="PATIENT_UPLOADED", issuer_organisation__isnull=True),
            ),
        ]

    def __str__(self) -> str:
        return self.title

    @property
    def path(self) -> Path:
        return storage_path_for(self.storage_key)

    def read_bytes(self) -> bytes:
        return self.path.read_bytes()

    def verify_integrity(self) -> bool:
        """Recompute SHA-256 over the stored bytes. False when missing or changed."""
        try:
            data = self.read_bytes()
        except OSError:
            return False
        return hashlib.sha256(data).hexdigest() == self.sha256

    def delete_file(self) -> None:
        try:
            self.path.unlink()
        except OSError:
            pass


def delete_file_for(storage_key: str) -> None:
    try:
        storage_path_for(storage_key).unlink()
    except OSError:
        pass


def new_storage_key() -> str:
    return uuid.uuid4().hex + ".bin"
