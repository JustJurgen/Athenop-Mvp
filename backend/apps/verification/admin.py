from django.contrib import admin

from .models import VerificationChallenge


@admin.register(VerificationChallenge)
class VerificationChallengeAdmin(admin.ModelAdmin):
    list_display = ("created_at", "grant", "expires_at", "used_at")
    readonly_fields = ("id", "grant", "token_hash", "expires_at", "used_at", "created_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
