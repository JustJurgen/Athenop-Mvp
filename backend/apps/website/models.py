"""A pilot / partner enquiry from the public site. No health data, ever."""

from django.db import models


class PilotEnquiry(models.Model):
    id = models.AutoField(primary_key=True)
    organisation = models.CharField(max_length=160)
    name = models.CharField(max_length=120)
    email = models.EmailField(max_length=254)
    role = models.CharField(max_length=80)
    interest = models.CharField(max_length=40)
    message = models.TextField(max_length=2000)
    country = models.CharField(max_length=2, default="BE")
    created_at = models.DateTimeField(auto_now_add=True)
    client_ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.organisation} - {self.name}"
