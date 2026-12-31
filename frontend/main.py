"""Flet entry point at the project root (flet run / flet build expect main.py here).

The app itself lives in athenop_app/ so it can also be served as an ASGI web app (athenop_app.asgi:app).
"""

import flet as ft

from athenop_app.main import main

if __name__ == "__main__":
    ft.run(main)
