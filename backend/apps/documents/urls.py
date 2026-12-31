from django.urls import path

from .api import DocumentContent, DocumentDetail, DocumentsView

urlpatterns = [
    path("documents", DocumentsView.as_view(), name="documents"),
    path("documents/<uuid:id>", DocumentDetail.as_view(), name="document"),
    path("documents/<uuid:id>/content", DocumentContent.as_view(), name="document-content"),
]
