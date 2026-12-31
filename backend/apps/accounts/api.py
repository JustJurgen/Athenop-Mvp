"""POST /api/auth/login, POST /api/auth/logout, GET /api/me."""

from apps.audit.services import client_ip_from
from athenop_shared.schemas import LoginRequest, MeView
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .services import authenticate_login, revoke_token


class LoginView(APIView):
    """Public (rate-limited inside the service). Answer is identical for every failure reason."""

    permission_classes = [AllowAny]
    authentication_classes = []  # no credentials are read here

    def post(self, request):
        data = LoginRequest.model_validate(request.data)  # ValidationError -> 400 via the handler
        result = authenticate_login(email=data.email, password=data.password, client_ip=client_ip_from(request))
        return Response({"token": result.token, "expiry": result.expiry}, status=status.HTTP_200_OK)


class LogoutView(APIView):
    def post(self, request):
        revoke_token(request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeEndpoint(APIView):
    def get(self, request):
        user = request.user
        profile = user.patient_profile_or_none()
        memberships = [
            {
                "organisation_id": str(m.organisation_id),
                "organisation_name": m.organisation.name,
                "role": str(m.role),
                "is_active": m.is_active,
            }
            for m in user.memberships.select_related("organisation").all()
        ]
        body = MeView(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            is_patient=profile is not None,
            patient_ref=profile.patient_ref if profile else None,
            memberships=memberships,
        ).model_dump(mode="json")
        return Response(body)
