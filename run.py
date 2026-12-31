#!/usr/bin/env python3
"""AthenOp - one command to run the whole system.

    python run.py            # website + API + app, then opens the browser
    python run.py --no-open  # same, without opening a browser
    python run.py --reset    # reset the fictional demo data first
    python run.py --check    # install, migrate, run the test suite and exit

What it does, in order:
  1. creates .venv (Python 3.12+) and installs the pinned requirements
  2. migrates the database (SQLite by default; PostgreSQL when DATABASE_URL is set)
  3. seeds the fictional demo data (DEMO_MODE=1 by default)
  4. starts Django (website + API) on :8000 and the Flet app on :8550
  5. waits until both answer, prints the addresses and opens the browser
Ctrl+C stops both processes.
"""

from __future__ import annotations

import argparse
import os
import platform
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
VENV = ROOT / ".venv"
PYTHON = VENV / ("Scripts/python.exe" if platform.system() == "Windows" else "bin/python")
API_PORT = int(os.environ.get("ATHENOP_API_PORT", "8000"))
APP_PORT = int(os.environ.get("ATHENOP_APP_PORT", "8550"))


def log(message: str) -> None:
    print(f"\033[1;36m[athenop]\033[0m {message}", flush=True)


def run(cmd: list[str], **kwargs) -> None:
    log("$ " + " ".join(str(c) for c in cmd[1:]))
    subprocess.run(cmd, check=True, cwd=ROOT, **kwargs)


def ensure_venv() -> None:
    if not PYTHON.exists():
        log("Creating virtual environment (.venv) ...")
        run([sys.executable, "-m", "venv", str(VENV)])
    marker = VENV / ".installed"
    requirements = ROOT / "requirements.txt"
    if not marker.exists() or marker.stat().st_mtime < requirements.stat().st_mtime:
        log("Installing dependencies (first run only) ...")
        run([str(PYTHON), "-m", "pip", "install", "-q", "--upgrade", "pip"])
        run(
            [
                str(PYTHON),
                "-m",
                "pip",
                "install",
                "-q",
                "-r",
                str(requirements),
                "-e",
                str(ROOT / "shared"),
                "-e",
                str(FRONTEND),
            ]
        )
        marker.write_text("ok")
    else:
        log("Dependencies already installed.")


def manage(*args: str) -> None:
    env = {**os.environ, "DJANGO_SETTINGS_MODULE": "config.settings.local", "PYTHONPATH": str(ROOT / "shared")}
    run([str(PYTHON), str(BACKEND / "manage.py"), *args], env=env)


def prepare_database(reset: bool) -> None:
    log("Migrating database ...")
    manage("migrate", "--noinput")
    if os.environ.get("DEMO_MODE", "1") not in {"0", "false", "False"}:
        args = ["seed_demo"] + (["--reset"] if reset else []) + ["--with-platform-admin"]
        manage(*args)
    log("Collecting static files ...")
    manage("collectstatic", "--noinput")


def wait_for(url: str, name: str, timeout: float = 60) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                if response.status == 200:
                    return True
        except Exception:
            time.sleep(0.5)
    log(f"WARNING: {name} did not answer on {url} within {timeout:.0f}s")
    return False


def run_tests() -> None:
    log("Running the test suite (shared rules, Django API T01-T25, app client) ...")
    run([str(PYTHON), "-m", "pytest"], env={**os.environ, "PYTHONPATH": str(ROOT / "shared")})


def serve(open_browser: bool) -> int:
    env = {**os.environ, "DJANGO_SETTINGS_MODULE": "config.settings.local", "PYTHONPATH": str(ROOT / "shared")}
    env.setdefault("DEMO_MODE", "1")
    env.setdefault("ATHENOP_API_URL", f"http://127.0.0.1:{API_PORT}")
    env.setdefault("ATHENOP_DEMO_PASSWORD", os.environ.get("DEMO_PASSWORD", "AthenOp-Demo-2026!"))
    website = f"http://127.0.0.1:{API_PORT}/"
    app_url = f"http://127.0.0.1:{APP_PORT}/app/"
    # The website's demo button must point at the app's real port.
    env.setdefault("FLET_APP_URL", app_url)

    procs: list[subprocess.Popen] = []
    try:
        log(f"Starting Django (website + API) on http://127.0.0.1:{API_PORT} ...")
        procs.append(
            subprocess.Popen(
                [str(PYTHON), str(BACKEND / "manage.py"), "runserver", f"127.0.0.1:{API_PORT}", "--noreload"],
                cwd=BACKEND,
                env=env,
            )
        )
        wait_for(f"http://127.0.0.1:{API_PORT}/health/", "Django")
        log(f"Starting the AthenOp app (Flet) on http://127.0.0.1:{APP_PORT} ...")
        procs.append(
            subprocess.Popen(
                [
                    str(VENV / ("Scripts/uvicorn.exe" if platform.system() == "Windows" else "bin/uvicorn")),
                    "athenop_app.asgi:app",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(APP_PORT),
                ],
                cwd=FRONTEND,
                env=env,
            )
        )
        wait_for(app_url, "Flet app")
        print()
        log("AthenOp is running.  All data is fictional - DEMO ONLY.")
        log(f"  Website + demo : {website}")
        log(f"  App (web)      : {app_url}")
        log(f"  API health     : http://127.0.0.1:{API_PORT}/health/")
        log("  Demo accounts  : patient@demo.test  clinician@demo.test  admin@demo.test")
        log(f"  Password       : {env['ATHENOP_DEMO_PASSWORD']}")
        log("  Press Ctrl+C to stop.")
        print()
        if open_browser:
            webbrowser.open(website)
        while True:
            for p in procs:
                if p.poll() is not None:
                    log("A server stopped. Shutting down.")
                    return 1
            time.sleep(1)
    except KeyboardInterrupt:
        log("Stopping ...")
        return 0
    finally:
        for p in procs:
            if p.poll() is None:
                p.terminate()
        for p in procs:
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()


def failed(exc: subprocess.CalledProcessError) -> int:
    """A step failed: say which one, without a second Python traceback."""
    parts = exc.cmd[1:] if isinstance(exc.cmd, list) else [exc.cmd]
    command = " ".join(str(part).replace(str(ROOT), ".") for part in parts)
    log(f"ERROR: this step failed with exit code {exc.returncode}: {command}")
    log("The lines just above this message come from that step and explain the cause.")
    return exc.returncode or 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the whole AthenOp system with one command.")
    parser.add_argument("--no-open", action="store_true", help="do not open the browser")
    parser.add_argument("--reset", action="store_true", help="reset the fictional demo data first")
    parser.add_argument("--check", action="store_true", help="install, migrate and run the tests, then exit")
    args = parser.parse_args()
    os.chdir(ROOT)
    try:
        ensure_venv()
        # `--check` walks the same start path as a real first run (migrate, seed, static files),
        # so a fresh download is proven to start, not only to pass its tests.
        if args.check:
            prepare_database(reset=False)
            run_tests()
            return 0
        prepare_database(reset=args.reset)
        return serve(open_browser=not args.no_open and not os.environ.get("ATHENOP_NO_OPEN"))
    except subprocess.CalledProcessError as exc:
        return failed(exc)


if __name__ == "__main__":
    sys.exit(main())
