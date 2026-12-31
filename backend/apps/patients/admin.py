from django.contrib import admin

from .models import PatientLink, PatientProfile


@admin.register(PatientProfile)
class PatientProfileAdmin(admin.ModelAdmin):
    list_display = ("display_name", "patient_ref", "user", "status")
    search_fields = ("display_name", "patient_ref", "user__email")


@admin.register(PatientLink)
class PatientLinkAdmin(admin.ModelAdmin):
    list_display = ("patient", "organisation", "status", "clinic_patient_ref")
    list_filter = ("status", "organisation")
