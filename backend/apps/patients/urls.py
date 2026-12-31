from django.urls import path

from .api import PatientDetail, PatientList

urlpatterns = [
    path("patients", PatientList.as_view(), name="patients"),
    path("patients/<uuid:id>", PatientDetail.as_view(), name="patient"),
]
