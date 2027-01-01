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


# -- languages --------------------------------------------------------------------------
# English lives at "/", the other languages under /nl/, /fr/ and /es/. The choice is kept in
# a cookie; switching goes through the `set_language` view (see views.py).

LANGUAGE_COOKIE = "athenop_lang"
LANGUAGE_COOKIE_AGE = 365 * 24 * 3600


def language_without_prefix(path: str) -> str:
    """The path with a leading language code removed."""
    from apps.website.translations import LANGUAGE_CODES

    for code in LANGUAGE_CODES:
        if path == f"/{code}" or path.startswith(f"/{code}/"):
            return path[len(code) + 1 :] or "/"
    return path


class LanguageMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        from django.utils.translation import activate, deactivate, get_language_from_path

        language = get_language_from_path(request.path_info)
        active = language or "en"
        activate(active)  # makes {% url %} produce the address in the page's language
        request.LANGUAGE_CODE = active
        try:
            response = self.get_response(request)
        finally:
            deactivate()

        if language:
            # A visit in a language is a choice: remember it.
            if request.COOKIES.get(LANGUAGE_COOKIE) != language:
                response.set_cookie(
                    LANGUAGE_COOKIE,
                    language,
                    max_age=LANGUAGE_COOKIE_AGE,
                    httponly=True,
                    samesite="Lax",
                    secure=request.is_secure(),
                )
            return response

        remembered = request.COOKIES.get(LANGUAGE_COOKIE)
        if (
            remembered
            and remembered != "en"
            and request.method == "GET"
            and response.status_code == 200
            and "text/html" in response.get("Content-Type", "")
        ):
            # Same page, in the language the visitor chose earlier.
            query = request.META.get("QUERY_STRING", "")
            target = f"/{remembered}{request.path_info}" + (f"?{query}" if query else "")
            from django.http import HttpResponseRedirect

            return HttpResponseRedirect(target)
        return response
