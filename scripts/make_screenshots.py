#!/usr/bin/env python3
"""Make the screenshots for the report and the documentation, in the current house style.

    python scripts/make_screenshots.py [output_dir]

Prerequisites: the demo is running (`./start.sh --reset` in another terminal) and Playwright with Chromium is
available in this environment (`.venv/bin/pip install playwright && .venv/bin/python -m playwright install
chromium`). Flutter draws its text on a canvas, so the script switches on Flutter's accessibility tree and
reads the labels of buttons and fields, like a screen reader would.
"""

from __future__ import annotations

import re
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

APP = "http://127.0.0.1:8550/app/"
SITE = "http://127.0.0.1:8000"
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "docs" / "screenshots"
SIZE = {"width": 1280, "height": 800}
CLIPBOARD = ["clipboard-read", "clipboard-write"]


class App:
    """Drives the app in its own browser context (the app is a single-page application: a new link in the
    same tab does not restart it, so every `open()` starts a fresh session)."""

    def __init__(self, browser):
        self.browser = browser
        self.page = None

    def labels(self) -> list[str]:
        return self.page.evaluate(
            "() => Array.from(document.querySelectorAll('flt-semantics'))"
            ".map(e => (e.getAttribute('aria-label') || e.textContent || '').trim()).filter(Boolean)"
        )

    def wait_for(self, needle: str, timeout: float = 15) -> bool:
        deadline = time.time() + timeout
        while time.time() < deadline:
            if any(needle in label for label in self.labels()):
                return True
            self.page.wait_for_timeout(400)
        return False

    def open(self, query: str) -> None:
        if self.page is not None:
            self.page.context.close()
        self.page = self.browser.new_context(viewport=SIZE, permissions=CLIPBOARD).new_page()
        self.page.goto(APP + query, wait_until="networkidle")
        self.page.wait_for_timeout(8000)
        self.page.evaluate(
            "() => { const e = document.querySelector('flt-semantics-placeholder');"
            " if (e) for (const t of ['click', 'mousedown', 'mouseup'])"
            " e.dispatchEvent(new MouseEvent(t, {bubbles: true})); }"
        )
        self.page.wait_for_timeout(1200)

    def click(self, label: str, nth: int = 0) -> None:
        """Activate the nth element whose label equals `label` (the shortest match first)."""
        ok = self.page.evaluate(
            "([label, nth]) => { const text = e => (e.getAttribute('aria-label') || e.textContent || '').trim();"
            " const all = Array.from(document.querySelectorAll('flt-semantics')).filter(e => text(e).includes(label))"
            ".sort((a, b) => text(a).length - text(b).length);"
            " if (nth >= all.length) return false; all[nth].click(); return true; }",
            [label, nth],
        )
        assert ok, f"nothing to click for {label!r}; screen has {self.labels()[:25]}"
        self.page.wait_for_timeout(1000)

    def click_topmost(self, label: str) -> None:
        ok = self.page.evaluate(
            "(label) => { const text = e => (e.getAttribute('aria-label') || e.textContent || '').trim();"
            " const all = Array.from(document.querySelectorAll('flt-semantics')).filter(e => text(e) === label)"
            ".sort((a, b) => a.getBoundingClientRect().top - b.getBoundingClientRect().top);"
            " if (!all.length) return false; all[0].click(); return true; }",
            label,
        )
        assert ok, f"nothing for {label!r}; screen has {self.labels()[:25]}"
        self.page.wait_for_timeout(1000)

    def click_last(self, label: str) -> None:
        """A dialog's own button: the last element with this exact label (dialogs are drawn last)."""
        ok = self.page.evaluate(
            "(label) => { const text = e => (e.getAttribute('aria-label') || e.textContent || '').trim();"
            " const all = Array.from(document.querySelectorAll('flt-semantics')).filter(e => text(e) === label);"
            " if (!all.length) return false; all[all.length - 1].click(); return true; }",
            label,
        )
        assert ok, f"no button {label!r}; screen has {self.labels()[:25]}"
        self.page.wait_for_timeout(1200)

    def type_token(self, token: str) -> None:
        self.page.evaluate("() => document.querySelector('textarea').focus()")
        self.page.wait_for_timeout(500)
        self.page.keyboard.insert_text(token)
        self.page.wait_for_timeout(500)
        assert self.page.evaluate("() => document.querySelector('textarea').value") == token

    def token_on_screen(self) -> str:
        self.click("Copy token")
        token = self.page.evaluate("() => navigator.clipboard.readText().catch(() => '')")
        if not token:
            self.page.evaluate("() => document.querySelector('textarea').focus()")
            self.page.wait_for_timeout(400)
            token = self.page.evaluate("() => document.querySelector('textarea').value")
        assert re.fullmatch(r"[A-Za-z0-9_-]{40,}", token), f"no token on screen, got {token!r}"
        return token

    def shot(self, name: str) -> None:
        self.page.wait_for_timeout(600)
        self.page.screenshot(path=str(OUT / f"{name}.png"))
        print(f"  wrote {OUT / f'{name}.png'}")


def app_screenshots(browser) -> None:
    a = App(browser)
    a.open("?lang=en")
    a.shot("01_login")

    a.open("?lang=en&role=clinician")
    a.shot("02_clinician_home")
    a.click("Request document")
    assert a.wait_for("Send request to patient")
    a.shot("03_new_request")
    a.click("Send request to patient")

    a.click("Switch role")
    a.click("Continue as Patient")
    assert a.wait_for("My health documents")
    a.click("Requests")
    assert a.wait_for("Approve")
    a.shot("07_patient_inbox")
    a.click("Approve")
    assert a.wait_for("Approve this request?")
    a.click_last("Approve")
    assert a.wait_for("No open requests", timeout=8)
    a.page.wait_for_timeout(5000)  # let the confirmation bar disappear, so the next screenshot is clean

    a.click("Permissions")
    assert a.wait_for("Show verification code")
    a.click("Show verification code")
    assert a.wait_for("Copy token")
    a.shot("11_qr")
    token_a = a.token_on_screen()
    a.click("Create a new code")
    a.page.wait_for_timeout(1500)
    token_b = a.token_on_screen()

    a.click("Switch role")
    a.click("Continue as Clinician")
    a.click("Verify", nth=0)
    assert a.wait_for("Check permission")
    a.type_token(token_a)
    a.click("Check permission")
    assert a.wait_for("Verified - permission is valid")
    a.shot("14_result")

    a.click("Switch role")
    a.click("Continue as Patient")
    a.click("Permissions")
    a.click_topmost("Revoke")
    assert a.wait_for("Revoke this permission?")
    a.click_last("Revoke")
    assert a.wait_for("Revoked", timeout=8)

    a.click("Switch role")
    a.click("Continue as Clinician")
    a.click("Verify", nth=0)
    assert a.wait_for("Check permission")
    a.type_token(token_b)
    a.click("Check permission")
    assert a.wait_for("Denied - nothing is shown")
    a.shot("18_denied_after_revoke")

    a.click("Switch role")
    a.click("Continue as Patient")
    a.click("Activity")
    a.shot("17_activity")

    a.click("Switch role")
    a.click("Continue as Clinic admin")
    a.click("Clinic events")
    assert a.wait_for("Audit chain intact")
    a.shot("19_admin_chain")
    a.page.context.close()


def site_screenshots(browser) -> None:
    page = browser.new_page(viewport=SIZE)
    for name, path in (
        ("web_home", "/"),
        ("web_funding", "/investors-and-funding/"),
        ("web_security", "/security-and-privacy/"),
        ("web_about", "/about/"),
    ):
        page.goto(SITE + path, wait_until="networkidle")
        page.wait_for_timeout(500)
        page.screenshot(path=str(OUT / f"{name}.png"), full_page=True)
        print(f"  wrote {OUT / f'{name}.png'}")
    page.close()


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        app_screenshots(browser)
        site_screenshots(browser)
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
