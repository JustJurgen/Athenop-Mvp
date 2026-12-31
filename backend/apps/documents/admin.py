from django.contrib import admin

from .models import Document


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ("title", "doc_type", "source", "patient", "issuer", "size_bytes", "created_at")
    list_filter = ("source", "doc_type")
    search_fields = ("title", "patient__display_name")
    readonly_fields = ("id", "storage_key", "sha256", "size_bytes", "created_at")
