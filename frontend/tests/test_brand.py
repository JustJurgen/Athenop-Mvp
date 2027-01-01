"""The brand files the website and the app share, and the web loader derived from them."""

import importlib.util
from pathlib import Path

import flet as ft
from PIL import Image

from athenop_app import components as ui

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "frontend" / "assets"


def _load_script():
    spec = importlib.util.spec_from_file_location("make_brand_assets", ROOT / "scripts" / "make_brand_assets.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_logo_and_derived_icons_exist_and_are_square():
    assert any((ASSETS / "branding" / name).exists() for name in ("logo.png", "logo.webp", "logo.jpg", "logo.jpeg"))
    for name in ("icon.png", "splash.png", "favicon.png", "icons/icon-192.png", "icons/icon-512.png"):
        image = Image.open(ASSETS / name)
        assert image.width == image.height, name
    assert Image.open(ASSETS / "icons/icon-192.png").size == (192, 192)
    assert Image.open(ASSETS / "icons/icon-512.png").size == (512, 512)


def test_web_loader_is_branded_and_keeps_the_flet_runtime():
    """The first screen a browser shows: AthenOp, not Flet's generic loading logo and title."""
    html = (ASSETS / "index.html").read_text(encoding="utf-8")
    assert "<title>AthenOp</title>" in html
    assert 'content="Flet application."' not in html
    assert 'id="loading"' not in html  # the Flet client removes that element at its first frame
    assert 'id="athenop-loader"' in html and "icons/icon-192.png" in html
    for needed in ("flutter_bootstrap.js", "var flet = {", 'name="viewport"'):
        assert needed in html, needed  # without these the app would not start at all
    manifest = (ASSETS / "manifest.json").read_text(encoding="utf-8")
    assert '"name": "AthenOp"' in manifest and '"background_color": "#10243A"' in manifest


def test_web_loader_matches_what_the_script_generates():
    """The committed loader is what `scripts/make_brand_assets.py` writes with the installed Flet version."""
    script = _load_script()
    before = (ASSETS / "index.html").read_text(encoding="utf-8")
    assert script.write_web_loader(script.BRAND_NAVY)
    assert (ASSETS / "index.html").read_text(encoding="utf-8") == before


def test_full_width_card_is_bounded_so_its_text_wraps():
    """A card in a Row without `expand` gets no maximum width and would run off a phone screen."""
    card = ft.Container(content=ft.Text("a long sentence that must wrap on a phone"))
    row = ui.full_width(card)
    assert card.expand is True and row.expand is True
