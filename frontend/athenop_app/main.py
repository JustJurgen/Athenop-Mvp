"""AthenOp app - desktop and mobile entry point (`flet run` / `flet build apk|ipa`).

The same screens run in the browser via asgi.py. The app talks ONLY to the JSON API
through athenop_shared.ApiClient; it never contains Django code or a database driver.
"""

import flet as ft

from .state import Session


async def main(page: ft.Page):
    await Session(page).boot()


if __name__ == "__main__":
    ft.run(main)
