from django.urls import path

from .api import AuditChainExport, AuditChainReport, AuditEventList

urlpatterns = [
    path("audit-events", AuditEventList.as_view(), name="audit-events"),
    path("audit-chain", AuditChainReport.as_view(), name="audit-chain"),
    path("audit-chain/export", AuditChainExport.as_view(), name="audit-chain-export"),
]
