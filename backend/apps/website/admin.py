from django.contrib import admin

from .models import PilotEnquiry


@admin.register(PilotEnquiry)
class PilotEnquiryAdmin(admin.ModelAdmin):
    list_display = ("created_at", "organisation", "name", "role", "interest", "email")
    list_filter = ("interest",)
    search_fields = ("organisation", "name", "email")
    readonly_fields = ("created_at", "client_ip", "country")
