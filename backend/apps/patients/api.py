"""GET /api/patients (clinician: linked patients) and GET /api/patients/{id}."""

from athenop_shared.schemas import PatientDocumentRef, PatientSummary
from rest_framework.response import Response
from rest_framework.views import APIView

from .policies import get_patient_or_404, linked_patients_for


def _summary(patient, link=None, *, with_documents: bool = False) -> dict:
    return PatientSummary(
        id=patient.id,
        patient_ref=patient.patient_ref,
        display_name=patient.display_name,
        clinic_patient_ref=link.clinic_patient_ref if link else None,
        documents=[
            PatientDocumentRef(id=d.id, title=d.title, doc_type=d.doc_type, source=d.source)
            for d in patient.documents.all()
        ]
        if with_documents
        else [],
    ).model_dump(mode="json")


class PatientList(APIView):
    def get(self, request):
        user = request.user
        if user.patient_profile_or_none() is not None:
            return Response([_summary(user.patient_profile_or_none())])
        links = list(linked_patients_for(user)[:500])
        return Response([_summary(link.patient, link) for link in links])


class PatientDetail(APIView):
    def get(self, request, id):
        patient = get_patient_or_404(request.user, id)
        link = None
        if request.user.patient_profile_or_none() is None:
            link = linked_patients_for(request.user).filter(patient=patient).first()
        # Titles only: a clinician must be able to name ONE document in a request (blueprint step 1).
        return Response(_summary(patient, link, with_documents=True))
