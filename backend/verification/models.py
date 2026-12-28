from django.db import models

from consent.models import ConsentGrant


class VerificationChallenge(models.Model):
    grant = models.ForeignKey(
        ConsentGrant,
        on_delete=models.CASCADE,
        related_name="challenges",
    )
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
