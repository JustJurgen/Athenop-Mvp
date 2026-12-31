"""Security headers for every response (website and API).

Content-Security-Policy: everything is same-origin; nothing is loaded from a CDN.
"""

CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "  # inline <style> in templates; no external fonts
    "img-src 'self' data:; "
    "font-src 'self'; "
    "connect-src 'self'; "
    "frame-ancestors 'none'; "
    "base-uri 'self'; "
    "form-action 'self'"
)

HEADERS = {
    "Content-Security-Policy": CSP,
    "Referrer-Policy": "same-origin",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}


class SecurityHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        for name, value in HEADERS.items():
            if name not in response.headers:
                response[name] = value
        return response


class ApiErrorJsonMiddleware:
    """Keep the JSON error contract on /api/* even when DEBUG shows technical HTML pages."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if (
            request.path.startswith("/api/")
            and response.status_code in (403, 404, 405, 429, 500)
            and "text/html" in response.get("Content-Type", "")
        ):
            from django.http import JsonResponse

            code = {403: "FORBIDDEN", 404: "NOT_FOUND", 405: "VALIDATION_ERROR", 429: "TOO_MANY_REQUESTS"}.get(
                response.status_code, "UNKNOWN"
            )
            return JsonResponse(
                {"error": code, "message": "The request could not be completed."}, status=response.status_code
            )
        return response
