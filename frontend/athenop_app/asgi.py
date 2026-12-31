"""Production web entry point: `uvicorn athenop_app.asgi:app --port 8550`.

Flet's prebuilt web client is served from this process (no CDN: `no_cdn=True`), and each browser
tab gets its own Session with its own token in memory.
"""

import flet as ft

from .main import main

_flet_app = ft.run(main, export_asgi_app=True, no_cdn=True, name="app", view=ft.AppView.FLET_APP)


class RootRedirect:
    """Make http://host:port/ open the app directly (Flet mounts it at /app)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["path"] in ("", "/"):
            await send({"type": "http.response.start", "status": 307, "headers": [(b"location", b"/app/")]})
            await send({"type": "http.response.body", "body": b""})
            return
        await self.app(scope, receive, send)


app = RootRedirect(_flet_app)
