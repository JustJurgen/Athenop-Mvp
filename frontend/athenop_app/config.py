"""App configuration. Everything the packaged app needs comes from here.

ATHENOP_API_URL         backend base URL (default: the local one-command demo)
ATHENOP_DEMO_PASSWORD   password used by the demo quick-login buttons

A packaged mobile app has no environment variables: `scripts/build_mobile.py` writes both values into
`build_config.py` (generated, never committed) before running `flet build`.

Branding lives in frontend/assets/ (one folder, shared with the website): replace
branding/logo.* and rerun `python scripts/make_brand_assets.py` for the icon and splash.
"""

import os
from pathlib import Path

PRODUCT_NAME = "AthenOp"


def _baked(name: str) -> str | None:
    """A value written into the package by scripts/build_mobile.py (absent in the launcher and in tests)."""
    try:
        from . import build_config  # generated only for packaged builds
    except ImportError:
        return None
    return getattr(build_config, name, None)


def _setting(env_name: str, default: str) -> str:
    """Environment first (launcher, tests), else the value baked in at build time."""
    return os.environ.get(env_name) or _baked(env_name) or default


API_URL = _setting("ATHENOP_API_URL", "http://127.0.0.1:8000").rstrip("/")
DEMO_PASSWORD = _setting("ATHENOP_DEMO_PASSWORD", "AthenOp-Demo-2026!")
REQUEST_TIMEOUT = float(os.environ.get("ATHENOP_REQUEST_TIMEOUT", "10"))

# Brand palette: the exact brand colours. Derived neutrals keep text readable.
NAVY = "#10243A"  # Deep Navy: headings, primary buttons, footer
NAVY_DEEP = "#0B1A2B"
NAVY_SOFT = "#1B3552"
MINT = "#8EE7C6"  # Fresh Mint: accents, active state, on dark surfaces
TEAL = "#177A78"  # Deep Teal: readable accent text and icons on white
TEAL_LIGHT = "#E3F5EC"
SAGE = "#B8D8C8"
SOFT_MINT = "#C4E3D7"
PAPER = "#F8F8F8"  # Cloud White
CREAM = "#F7F5EE"
WHITE = "#FFFFFF"
INK = NAVY
MUTED = "#586A7E"
LINE = "#DDE4EA"
GREEN = TEAL
GREEN_LIGHT = "#E3F5EC"
RED = "#B3261E"
RED_LIGHT = "#FBE9E7"
AMBER = "#8F5F00"
AMBER_LIGHT = "#FFF3D1"
ORANGE = "#9A5B00"
ORANGE_LIGHT = "#FFF0DD"

# Brand files (relative to the assets folder; the first existing logo format wins).
ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
LOGO_NAMES = ("logo.png", "logo.webp", "logo.jpg", "logo.jpeg")
FONT_NAME = "Inter"  # the website's typeface (SIL Open Font License), see assets/fonts/


def logo_file() -> str:
    """`branding/<name>` of the logo tile, as served from the assets folder."""
    for name in LOGO_NAMES:
        if (ASSETS_DIR / "branding" / name).is_file():
            return f"branding/{name}"
    return "branding/logo.jpg"


def mark_file() -> str:
    """The mark alone on a transparent background (for dark surfaces); falls back to the tile."""
    return "branding/mark.svg" if (ASSETS_DIR / "branding" / "mark.svg").is_file() else logo_file()
