"""Brand files: logo, mark, flags, team photos. All live in one folder that can be replaced.

`frontend/assets/` is the single source for the website and the app:
    branding/logo.png|jpg|jpeg|webp   the logo as a square tile (required)
    branding/mark.svg                the mark alone, for dark backgrounds (optional)
    flags/<code>.svg                 language switcher flags
    team/<slug>.jpg|jpeg|png|webp    team photos, found by the slug in apps/website/team.json (any file name
                                     that reads the same, such as "Jurgen Paulus.JPG", is found too; see
                                     scripts/add_team_photo.py for a one-command photo that is cropped and
                                     web-sized for you)
"""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from django.conf import settings
from django.templatetags.static import static

ASSETS = Path(settings.BRAND_ASSETS_DIR)
LOGO_NAMES = ("logo.png", "logo.webp", "logo.jpg", "logo.jpeg")
PHOTO_EXTENSIONS = ("jpg", "jpeg", "png", "webp")


def _first_existing(*parts: str, names) -> str | None:
    """First file that exists, in the given order. Upper-case extensions (.JPG, .PNG) count too."""
    folder = ASSETS.joinpath(*parts)
    for name in names:
        stem, dot, extension = name.partition(".")
        for candidate in (name, f"{stem}.{extension.upper()}") if dot else (name,):
            if (folder / candidate).is_file():
                return "/".join((*parts, candidate))
    return None


def logo_url() -> str:
    """The logo tile. Replacing the file (any of the supported formats) is enough."""
    found = _first_existing("branding", names=LOGO_NAMES)
    return static(found or "branding/logo.jpg")


def mark_url() -> str:
    """The mark alone on a transparent background, for use on dark surfaces."""
    if (ASSETS / "branding" / "mark.svg").is_file():
        return static("branding/mark.svg")
    return logo_url()


def flag_url(code: str) -> str:
    return static(f"flags/{code}.svg")


def _plain(stem: str) -> str:
    """`Jurgen Paulus.JPG`, `jurgen_paulus.jpeg` and `JÜRGEN-PAULUS.png` all count as the same name."""
    ascii_stem = "".join(ch for ch in unicodedata.normalize("NFKD", stem) if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", "-", ascii_stem.lower()).strip("-")


def team_photo_url(slug: str) -> str | None:
    """The member's photo: `<slug>.jpg|jpeg|png|webp` in assets/team, or any image whose file name
    (case, spaces, underscores and accents aside) is the slug. Read on every request: a photo dropped
    into the folder shows on the next visit, without restarting anything."""
    found = _first_existing("team", names=[f"{slug}.{ext}" for ext in PHOTO_EXTENSIONS])
    if found:
        return static(found)
    wanted = _plain(slug)
    folder = ASSETS / "team"
    if folder.is_dir():
        for candidate in sorted(folder.iterdir()):
            if candidate.suffix.lower().lstrip(".") in PHOTO_EXTENSIONS and _plain(candidate.stem) == wanted:
                return static("/".join(("team", candidate.name)))
    return None
