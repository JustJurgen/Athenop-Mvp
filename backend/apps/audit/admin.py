from django.contrib import admin

from .models import AuditEvent


@admin.register(AuditEvent)
class AuditEventAdmin(admin.ModelAdmin):
    """Read-only in the admin too: the changelist has no save/delete permissions."""

    list_display = (
        "occurred_at",
        "event_type",
        "outcome",
        "actor",
        "organisation",
        "patient",
        "target_label",
        "reason",
    )
    list_filter = ("event_type", "outcome", "organisation")
    search_fields = ("target_label", "actor__full_name", "reason")
    date_hierarchy = "occurred_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
