from django.urls import path

from .api import AccessRequestDecision, AccessRequestDetail, AccessRequestsView, ConsentList, ConsentRevoke

urlpatterns = [
    path("access-requests", AccessRequestsView.as_view(), name="access-requests"),
    path("access-requests/<uuid:id>", AccessRequestDetail.as_view(), name="access-request"),
    path("access-requests/<uuid:id>/decision", AccessRequestDecision.as_view(), name="access-request-decision"),
    path("consents", ConsentList.as_view(), name="consents"),
    path("consents/<uuid:id>/revoke", ConsentRevoke.as_view(), name="consent-revoke"),
]
