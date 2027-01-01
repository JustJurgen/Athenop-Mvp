"""GET /api/audit-events.

The patient sees only events about their own profile. A clinic admin sees only
events of the clinics they administer. Everyone else receives 403. The reason
code of a denial is included: the audit log keeps the exact reason.
"""

from apps.audit.models import AuditEvent
from apps.website.exceptions import ApiError
from athenop_shared.enums import ErrorCode
from athenop_shared.schemas import AuditEventView
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView


class AuditEventList(APIView):
    def get(self, request):
        user = request.user
        profile = getattr(user, "patient_profile", None)
        admin_org_ids = list(
            user.memberships.filter(is_active=True, role="CLINIC_ADMIN").values_list("organisation_id", flat=True)
        )
        if profile is not None:
            qs = AuditEvent.objects.filter(patient=profile)
        elif admin_org_ids:
            qs = AuditEvent.objects.filter(organisation_id__in=admin_org_ids)
        else:
            raise ApiError(ErrorCode.FORBIDDEN, status.HTTP_403_FORBIDDEN)
        events = list(qs[:500])
        viewer_is_patient = profile is not None
        body = []
        for e in events:
            actor = "You" if (viewer_is_patient and e.actor_id == user.id) else _actor_label(e)
            body.append(
                AuditEventView(
                    id=e.id,
                    occurred_at=e.occurred_at,
                    event_type=e.event_type,
                    outcome=e.outcome,
                    actor=actor,
                    target=e.target_label or "Account",
                    reason=e.reason or None,
                ).model_dump(mode="json")
            )
        return Response(body)


def _actor_label(event: AuditEvent) -> str:
    if event.actor_id is None:
        return "System"
    name = event.actor.full_name
    if event.organisation_id is not None:
        return f"{name} · {event.organisation.name}"  # never nested brackets when a name itself contains brackets
    return name
