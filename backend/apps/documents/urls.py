from django.urls import path

from .api import DocumentContent, DocumentDetail, DocumentSignature, DocumentsView, SigningKeyDetail

urlpatterns = [
    path("documents", DocumentsView.as_view(), name="documents"),
    path("documents/<uuid:id>", DocumentDetail.as_view(), name="document"),
    path("documents/<uuid:id>/content", DocumentContent.as_view(), name="document-content"),
    path("documents/<uuid:id>/signature", DocumentSignature.as_view(), name="document-signature"),
    path("signing-keys/<str:fingerprint>", SigningKeyDetail.as_view(), name="signing-key"),
]
