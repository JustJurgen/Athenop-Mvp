"""Document endpoints: upload, metadata, content (fresh authorisation every time)."""

from datetime import date

from apps.audit.services import client_ip_from
from apps.patients.policies import get_patient_or_404
from apps.website.exceptions import ApiError
from athenop_shared.enums import DocType, ErrorCode, EventType, Outcome, ReasonCode
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from .mappers import document_to_view
from .policies import get_document_or_404
from .services import acting_organisation, deliver_content, store_document
from .signing import ALGORITHM, receipt_for


class DocumentsView(APIView):
    """GET /api/documents (own documents) and POST /api/documents (multipart upload).

    On upload the server sets source and issuing clinic from the signed-in role (T24).
    """

    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get(self, request):
        owner = request.user.patient_profile_or_none()
        if owner is None:
            return Response([])  # clinicians never get a browse-all list; they see documents through requests
        docs = owner.documents.select_related("issuer", "issuer_organisation").all()
        return Response([document_to_view(d).model_dump(mode="json") for d in docs])

    def post(self, request):
        uploaded = request.FILES.get("file")
        if uploaded is None:
            raise ApiError(ErrorCode.VALIDATION_ERROR, message="Attach a file under 'file'.")
        title = (request.data.get("title") or "").strip()
        if not 1 <= len(title) <= 120:
            raise ApiError(ErrorCode.VALIDATION_ERROR, message="title is required (1-120 characters).")
        doc_type = str(request.data.get("doc_type") or "")
        try:
            DocType(doc_type)
        except ValueError as exc:
            raise ApiError(ErrorCode.VALIDATION_ERROR, message="Unknown doc_type.") from exc
        issued_raw = request.data.get("issued_on") or None
        issued_on = None
        if issued_raw:
            try:
                issued_on = date.fromisoformat(str(issued_raw))
            except ValueError as exc:
                raise ApiError(ErrorCode.VALIDATION_ERROR, message="issued_on must be YYYY-MM-DD.") from exc
        patient_id = request.data.get("patient_id")
        if patient_id:
            patient = get_patient_or_404(request.user, patient_id)  # a clinician issues for a linked patient
            organisation = patient.links.filter(organisation__status="ACTIVE", status="ACTIVE").first()
            organisation = organisation.organisation if organisation else None
            if organisation is None or request.user.active_membership(organisation.pk) is None:
                raise ApiError(ErrorCode.FORBIDDEN)
        else:
            patient = request.user.patient_profile_or_none()
            organisation = None
            if patient is None:
                raise ApiError(ErrorCode.FORBIDDEN)
        document = store_document(
            actor=request.user,
            patient=patient,
            file=uploaded,
            title=title,
            doc_type=doc_type,
            issued_on=issued_on,
            organisation=organisation,
            client_ip=client_ip_from(request),
        )
        return Response(document_to_view(document).model_dump(mode="json"), status=status.HTTP_201_CREATED)


class DocumentDetail(APIView):
    def get(self, request, id):
        document = get_document_or_404(request.user, id, now=timezone.now())
        return Response(document_to_view(document).model_dump(mode="json"))


def _audit_hidden_denial(request, document_id, *, now):
    """The caller gets 404 (existence hidden), but the attempt on an existing document is audited."""
    from apps.audit.services import record
    from apps.documents.models import Document as DocumentModel

    document = DocumentModel.objects.select_related("patient", "issuer_organisation").filter(pk=document_id).first()
    if document is None:
        return
    record(
        EventType.DOCUMENT_CONTENT_READ,
        actor=request.user,
        patient=document.patient,
        organisation=acting_organisation(request.user, document),
        target=document,
        outcome=Outcome.DENIED,
        reason=ReasonCode.NO_VALID_GRANT,
        client_ip=client_ip_from(request),
        occurred_at=now,
    )


class DocumentContent(APIView):
    """GET /api/documents/{id}/content. Bytes are delivered only after a live authorisation check."""

    def get(self, request, id):
        now = timezone.now()
        try:
            document = get_document_or_404(request.user, id, now=now)
        except ApiError as exc:
            _audit_hidden_denial(request, id, now=now)
            raise exc
        content, headers = deliver_content(user=request.user, document=document, client_ip=client_ip_from(request))
        # Binary bytes: a plain Django response (DRF's JSONRenderer cannot render raw bytes).
        response = HttpResponse(content, status=200, content_type=headers.pop("Content-Type"))
        for name, value in headers.items():
            response[name] = value
        return response


class DocumentSignature(APIView):
    """GET /api/documents/{id}/signature: the receipt for one document.

    Signed-in users who may see the document's metadata get the signed fields, the signature and the
    public key, so the signature can be checked without this server (scripts/verify_document_signature.py).
    """

    def get(self, request, id):
        document = get_document_or_404(request.user, id, now=timezone.now())
        response = JsonResponse(receipt_for(document), status=200)
        response["Cache-Control"] = "no-store, private"
        response["X-Content-Type-Options"] = "nosniff"
        return response


class SigningKeyDetail(APIView):
    """GET /api/signing-keys/{fingerprint}: the public half of a signing key (signed-in users only)."""

    def get(self, request, fingerprint):
        from .models import SigningKey

        try:
            key = SigningKey.objects.select_related("organisation").get(fingerprint=fingerprint)
        except SigningKey.DoesNotExist as exc:
            raise ApiError(ErrorCode.NOT_FOUND, status.HTTP_404_NOT_FOUND) from exc
        return Response(
            {
                "fingerprint": key.fingerprint,
                "algorithm": ALGORITHM,
                "public_key": key.public_key,
                "organisation": key.organisation.name if key.organisation_id else None,
                "created_at": key.created_at,
            }
        )
