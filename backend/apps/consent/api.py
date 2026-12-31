"""Access requests, decisions, consents and revoke. Thin views; rules live in services."""

from apps.audit.services import client_ip_from
from apps.website.exceptions import ApiError
from athenop_shared.enums import ErrorCode, RequestStatus
from athenop_shared.schemas import CreateAccessRequest, DecisionRequest
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .mappers import grant_to_view, request_to_view
from .models import AccessRequest, ConsentGrant
from .policies import get_request_or_404
from .services import create_request, decide, revoke_grant


class AccessRequestsView(APIView):
    """GET /api/access-requests[?status=] (incoming for a patient, own for a clinician) and
    POST /api/access-requests (clinician only: one document, one purpose, one expiry)."""

    def get(self, request):
        status_filter = request.query_params.get("status")
        if status_filter and status_filter not in {s.value for s in RequestStatus}:
            raise ApiError(ErrorCode.VALIDATION_ERROR, message="Unknown status filter.")
        profile = request.user.patient_profile_or_none()
        qs = AccessRequest.objects.select_related(
            "patient",
            "document__patient",
            "document__issuer",
            "document__issuer_organisation",
            "requester",
            "organisation",
            "grant",
        ).order_by("-created_at")
        if profile is not None:
            qs = qs.filter(patient=profile)
        else:
            qs = qs.filter(requester=request.user)
        if status_filter:
            qs = qs.filter(status=status_filter)
        return Response([request_to_view(r).model_dump(mode="json") for r in qs[:200]])

    def post(self, request):
        data = CreateAccessRequest.model_validate(request.data)  # ValidationError -> 400 via the handler
        obj = create_request(actor=request.user, data=data, client_ip=client_ip_from(request))
        return Response(request_to_view(obj).model_dump(mode="json"), status=status.HTTP_201_CREATED)


class AccessRequestDetail(APIView):
    def get(self, request, id):
        obj = get_request_or_404(request.user, id)
        return Response(request_to_view(obj).model_dump(mode="json"))


class AccessRequestDecision(APIView):
    """POST /api/access-requests/{id}/decision {"decision": APPROVE|DECLINE|CANCEL}."""

    def post(self, request, id):
        data = DecisionRequest.model_validate(request.data)
        obj, grant = decide(
            actor=request.user,
            request_id=id,
            decision=str(data.decision),
            note=data.note,
            client_ip=client_ip_from(request),
        )
        body = {
            "request": request_to_view(obj).model_dump(mode="json"),
            "grant": grant_to_view(grant).model_dump(mode="json") if grant else None,
        }
        return Response(body, status=status.HTTP_200_OK)


class ConsentList(APIView):
    """GET /api/consents - the patient's grants (active, revoked, expired)."""

    def get(self, request):
        profile = request.user.patient_profile_or_none()
        if profile is None:
            raise ApiError(ErrorCode.FORBIDDEN, status.HTTP_403_FORBIDDEN)
        grants = (
            ConsentGrant.objects.select_related(
                "request__patient",
                "request__document__patient",
                "request__document__issuer",
                "request__document__issuer_organisation",
                "request__requester",
                "request__organisation",
            )
            .filter(request__patient=profile)
            .order_by("-created_at")
        )
        return Response([grant_to_view(g).model_dump(mode="json") for g in grants[:200]])


class ConsentRevoke(APIView):
    def post(self, request, id):
        grant = revoke_grant(actor=request.user, grant_id=id, client_ip=client_ip_from(request))
        return Response(grant_to_view(grant).model_dump(mode="json"), status=status.HTTP_200_OK)
