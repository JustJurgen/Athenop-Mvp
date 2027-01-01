"""Packaging rules for the mobile app: what goes into an APK or IPA, and what must stay out."""

import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
PYPROJECT = tomllib.loads((FRONTEND / "pyproject.toml").read_text(encoding="utf-8"))


def test_app_dependencies_carry_no_web_server_and_no_backend():
    """Found by the first real `flet build apk`: flet-web (the browser server) was bundled, and the local
    `athenop_shared` could not be installed from PyPI."""
    names = {dep.split(">")[0].split("=")[0].strip().lower() for dep in PYPROJECT["project"]["dependencies"]}
    assert names == {"flet", "athenop_shared", "httpx", "segno"}
    assert any(dep.startswith("flet-web") for dep in PYPROJECT["project"]["optional-dependencies"]["web"])


def test_flet_settings_cover_android_and_ios():
    flet = PYPROJECT["tool"]["flet"]
    assert flet["org"] == "eu.athenop" and flet["product"] == "AthenOp"
    assert (
        flet["android"]["package"] == "eu.athenop.app"
        and "android.permission.INTERNET" in flet["android"]["permissions"]
    )
    assert flet["ios"]["bundle_id"] == "eu.athenop.app"
    wheel = flet["dev_packages"]["athenop_shared"]
    assert wheel.startswith("../shared/dist/athenop_shared-")


def test_shared_wheel_name_matches_the_shared_package_version():
    shared = tomllib.loads((ROOT / "shared" / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert shared["name"] == "athenop_shared"
    assert (
        f"athenop_shared-{shared['version']}-py3-none-any.whl"
        in PYPROJECT["tool"]["flet"]["dev_packages"]["athenop_shared"]
    )


def test_icon_and_splash_have_the_sizes_flet_build_expects():
    from PIL import Image

    assert Image.open(FRONTEND / "assets" / "icon.png").size == (1024, 1024)
    assert (
        Image.open(FRONTEND / "assets" / "splash.png").size[0] == Image.open(FRONTEND / "assets" / "splash.png").size[1]
    )


def test_app_code_uses_no_web_only_modules():
    """Only asgi.py (the browser server's entry point) may mention the web package."""
    offenders = []
    for path in (FRONTEND / "athenop_app").glob("*.py"):
        if path.name == "asgi.py":
            continue
        text = path.read_text(encoding="utf-8")
        if "export_asgi_app" in text or "flet_web" in text or "fastapi" in text:
            offenders.append(path.name)
    assert offenders == []


def test_packaged_app_reads_the_backend_address_baked_in_at_build_time(monkeypatch):
    from athenop_app import config

    monkeypatch.delenv("ATHENOP_API_URL", raising=False)
    baked = {"ATHENOP_API_URL": "https://demo.example.org/"}
    monkeypatch.setattr(config, "_baked", baked.get)
    assert config._setting("ATHENOP_API_URL", "http://127.0.0.1:8000") == "https://demo.example.org/"
    monkeypatch.setenv("ATHENOP_API_URL", "http://127.0.0.1:8000")  # the environment still wins (launcher, tests)
    assert config._setting("ATHENOP_API_URL", "x") == "http://127.0.0.1:8000"
    monkeypatch.delenv("ATHENOP_API_URL")
    monkeypatch.setattr(config, "_baked", lambda name: None)  # no packaged value
    assert config._setting("ATHENOP_API_URL", "http://127.0.0.1:8000") == "http://127.0.0.1:8000"


@pytest.mark.parametrize(
    "url, message",
    [("", "set ATHENOP_API_URL"), ("http://demo.example.org", "https://"), ("https://demo.example.org", "`flutter`")],
)
def test_build_script_refuses_a_missing_or_unreachable_backend_address(url, message):
    """Without a usable address the script stops before anything is built; here no build tools are on the PATH."""
    env = {"PATH": "/nonexistent", "ATHENOP_API_URL": url}
    generated = FRONTEND / "athenop_app" / "build_config.py"
    existed = generated.exists()  # a real build running at the same time may have generated it
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "build_mobile.py"), "apk"],
        capture_output=True,
        text=True,
        env=env,
        cwd="/",
    )
    assert result.returncode == 1
    assert message in result.stdout
    assert generated.exists() == existed  # the refused build generated nothing
