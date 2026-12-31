from django.contrib import admin

from .models import AccessRequest, ConsentGrant


@admin.register(AccessRequest)
class AccessRequestAdmin(admin.ModelAdmin):
    list_display = ("created_at", "patient", "document", "requester", "organisation", "purpose", "status", "decided_at")
    list_filter = ("status", "purpose", "organisation")
    readonly_fields = ("id", "created_at", "decided_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(ConsentGrant)
class ConsentGrantAdmin(admin.ModelAdmin):
    list_display = ("created_at", "request", "status", "starts_at", "expires_at", "revoked_at")
    list_filter = ("status",)
    readonly_fields = ("id", "created_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
