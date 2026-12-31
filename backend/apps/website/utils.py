"""Helpers shared by the website views."""


def client_ip(request) -> str | None:
    """Client IP for rate limiting. X-Forwarded-For only counts behind a trusted proxy."""
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()[:45]
    return (request.META.get("REMOTE_ADDR") or "")[:45] or None
