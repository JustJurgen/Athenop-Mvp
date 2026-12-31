"""Short-lived, one-time QR challenges. Only the SHA-256 hash of the token is stored (T18)."""

import hashlib
import secrets
import uuid

from django.db import models
from django.utils import timezone


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_token() -> str:
    return secrets.token_urlsafe(32)  # 256 bits of entropy; this value goes into the QR and nowhere else


class VerificationChallenge(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    grant = models.ForeignKey("consent.ConsentGrant", on_delete=models.PROTECT, related_name="challenges")
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                name="challenge_expires_after_create", check=models.Q(expires_at__gt=models.F("created_at"))
            )
        ]

    def __str__(self) -> str:
        return f"challenge {self.id} ({'used' if self.used_at else 'unused'})"

    @property
    def is_expired(self) -> bool:
        return self.expires_at <= timezone.now()

    @property
    def is_used(self) -> bool:
        return self.used_at is not None
