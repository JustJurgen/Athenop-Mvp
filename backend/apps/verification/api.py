"""POST /api/verification-challenges (patient) and POST /api/verify (clinician)."""

from apps.audit.services import client_ip_from
from apps.consent.policies import get_grant_or_404_for_patient
from apps.documents.mappers import document_to_view
from apps.website.exceptions import ApiError
from athenop_shared.enums import VerifyResult
from athenop_shared.schemas import ChallengeCreated, CreateChallenge, VerifyRequest, VerifyResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from .services import create_challenge, verify_or_unknown


class ChallengeCreate(APIView):
    """The patient who owns the grant receives the raw token ONCE. Only its hash is stored."""

    def post(self, request):
        data = CreateChallenge.model_validate(request.data)
        grant = get_grant_or_404_for_patient(request.user, data.grant_id)
        challenge, raw_token = create_challenge(actor=request.user, grant=grant, client_ip=client_ip_from(request))
        return Response(
            ChallengeCreated(challenge_id=challenge.id, token=raw_token, expires_at=challenge.expires_at).model_dump(
                mode="json"
            ),
            status=status.HTTP_201_CREATED,
        )


class VerifyView(APIView):
    """200 with VERIFIED or DENIED (the check ran); 503 with UNKNOWN (it could not).

    Protected content is included only when the result is exactly VERIFIED.
    """

    def post(self, request):
        data = VerifyRequest.model_validate(request.data)
        try:
            decision, grant, _challenge = verify_or_unknown(
                clinician=request.user, raw_token=data.token, client_ip=client_ip_from(request)
            )
        except ApiError as exc:
            if exc.http_status == status.HTTP_503_SERVICE_UNAVAILABLE:
                return Response(
                    VerifyResponse(
                        result=VerifyResult.UNKNOWN, reason="SERVICE_UNAVAILABLE", checked_at=timezone.now()
                    ).model_dump(mode="json"),
                    status=status.HTTP_503_SERVICE_UNAVAILABLE,
                )
            raise
        if grant is not None and decision.result == VerifyResult.VERIFIED.value:
            document = grant.request.document
            body = VerifyResponse(
                result=decision.result,
                reason=decision.reason,
                document=document_to_view(document),
                content_url=f"/api/documents/{document.id}/content",
                grant_expires_at=grant.expires_at,
                checked_at=timezone.now(),
            )
        else:
            body = VerifyResponse(result=decision.result, reason=decision.reason, checked_at=timezone.now())
        return Response(body.model_dump(mode="json"), status=status.HTTP_200_OK)
