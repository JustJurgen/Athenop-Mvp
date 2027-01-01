"""GET /api/audit-events.

The patient sees only events about their own profile. A clinic admin sees only
events of the clinics they administer. Everyone else receives 403. The reason
code of a denial is included: the audit log keeps the exact reason.
"""

import json

from apps.audit.chain import verify
from apps.audit.models import AuditEvent
from apps.website.exceptions import ApiError
from athenop_shared.enums import ErrorCode
from athenop_shared.schemas import AuditEventView, ChainReportView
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


# ---------------------------------------------------------------------------
# Hash chain: live verification and an export that can be checked without the server
# ---------------------------------------------------------------------------


def _chain_scope(user):
    """(queryset of the viewer's own events, label) or None when the viewer may not see audit data."""
    profile = getattr(user, "patient_profile", None)
    if profile is not None:
        return None  # patients see their events in the list above; the chain is a clinic and platform tool
    if user.is_staff:
        return AuditEvent.objects.all(), "platform"
    admin_org_ids = list(
        user.memberships.filter(is_active=True, role="CLINIC_ADMIN").values_list("organisation_id", flat=True)
    )
    if not admin_org_ids:
        return None
    return AuditEvent.objects.filter(organisation_id__in=admin_org_ids), "clinic"


class AuditChainReport(APIView):
    """GET /api/audit-chain: recompute the whole chain and say whether it is intact."""

    def get(self, request):
        scope = _chain_scope(request.user)
        if scope is None:
            raise ApiError(ErrorCode.FORBIDDEN, status.HTTP_403_FORBIDDEN)
        own, _kind = scope
        report = verify(AuditEvent.objects.order_by("seq"))
        return Response(
            ChainReportView(
                ok=report.ok,
                events=report.events,
                own_events=own.count(),
                first_at=report.first_at,
                last_at=report.last_at,
                head=report.head,
                broken_at=report.broken_at,
                problems=report.problems,
            ).model_dump(mode="json")
        )


class AuditChainExport(APIView):
    """GET /api/audit-chain/export: the chain as a file.

    The viewer's own events carry their fields, so their hashes can be recomputed offline
    (scripts/verify_audit_export.py). Events of other clinics and patients are included as hashes
    only: they prove the chain was not cut, without revealing anything about them.
    """

    def get(self, request):
        from django.http import HttpResponse
        from django.utils import timezone

        scope = _chain_scope(request.user)
        if scope is None:
            raise ApiError(ErrorCode.FORBIDDEN, status.HTTP_403_FORBIDDEN)
        own, kind = scope
        own_ids = set(own.values_list("id", flat=True))
        events = []
        for e in AuditEvent.objects.order_by("seq"):
            row = {
                "seq": e.seq,
                "prev_hash": e.prev_hash,
                "event_hash": e.event_hash,
                "hash": e.hash,
            }
            if e.id in own_ids:
                row.update(
                    scope="own",
                    occurred_at=e.occurred_at.isoformat(),
                    event_type=e.event_type,
                    outcome=e.outcome,
                    actor_id=str(e.actor_id) if e.actor_id else "",
                    organisation_id=str(e.organisation_id) if e.organisation_id else "",
                    patient_id=str(e.patient_id) if e.patient_id else "",
                    target_ref=e.target_ref,
                    target_label=e.target_label,
                    reason=e.reason,
                    detail=e.detail,
                    client_ip=e.client_ip or "",
                )
            else:
                row["scope"] = "other"
            events.append(row)
        report = verify(AuditEvent.objects.order_by("seq"))
        body = {
            "format": "athenop-audit-chain/1",
            "exported_at": timezone.now().isoformat(),
            "viewer": kind,
            "algorithm": "sha256",
            "rule": "event_hash = SHA-256(canonical JSON of the event fields); "
            "hash = SHA-256(seq|prev_hash|event_hash)",
            "events_total": report.events,
            "chain_ok": report.ok,
            "head": report.head,
            "events": events,
        }
        stamp = timezone.now().strftime("%Y%m%d-%H%M%S")
        response = HttpResponse(json.dumps(body, indent=1, ensure_ascii=False), content_type="application/json")
        response["Content-Disposition"] = f'attachment; filename="athenop-audit-chain-{stamp}.json"'
        response["Cache-Control"] = "no-store, private"
        response["X-Content-Type-Options"] = "nosniff"
        return response
