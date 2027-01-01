"""Model -> shared view model."""

from apps.documents.signing import signature_status
from athenop_shared.schemas import DocumentView, PublicRef


def document_to_view(document) -> DocumentView:
    return DocumentView(
        id=document.id,
        title=document.title,
        doc_type=document.doc_type,
        source=document.source,
        sha256=document.sha256,
        size_bytes=document.size_bytes,
        issued_on=document.issued_on.isoformat() if document.issued_on else None,
        issuer=PublicRef(id=document.issuer_id, name=document.issuer.full_name) if document.issuer_id else None,
        issuer_organisation=PublicRef(id=document.issuer_organisation_id, name=document.issuer_organisation.name)
        if document.issuer_organisation_id
        else None,
        created_at=document.created_at,
        signature_status=signature_status(document) if document.signing_key_id is not None else "unsigned",
    )
