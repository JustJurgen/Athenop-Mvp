#!/usr/bin/env python3
"""Put a team photo on the website in one command (cropped, web-sized, shown immediately).

    python scripts/add_team_photo.py                       # it asks who and which photo
    python scripts/add_team_photo.py 1 ~/Pictures/jurgen.jpg
    python scripts/add_team_photo.py "Jurgen Paulus" jurgen.jpg

The photo is turned upright, cropped to a square (keeping the upper part, where a face usually is),
resized to 640 x 640 and saved as `frontend/assets/team/<slug>.jpg` (about 40-80 KB). The About page
reads that folder on every visit, so a refresh of the page is enough: nothing to restart.

Dropping a correctly named file into `frontend/assets/team/` yourself also works (see README,
"Team"). This script only saves you the cropping.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEAM_DIR = ROOT / "frontend" / "assets" / "team"
TEAM_FILE = ROOT / "backend" / "apps" / "website" / "team.json"
SIZE = 640


def members() -> list[dict]:
    return json.loads(TEAM_FILE.read_text(encoding="utf-8"))


def slugify(text: str) -> str:
    import re
    import unicodedata

    plain = "".join(ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")


def find_member(query: str) -> tuple[int, dict] | None:
    data = members()
    if query.isdigit() and 1 <= int(query) <= len(data):
        return int(query) - 1, data[int(query) - 1]
    query = query.strip().lower()
    for index, entry in enumerate(data):
        if query in {entry.get("slug", "").lower(), entry.get("name", "").lower()}:
            return index, entry
    return None


def list_members() -> None:
    print("Team members in team.json:")
    for index, entry in enumerate(members(), start=1):
        slug = entry.get("slug") or f"member-{index}"
        name = entry.get("name") or "(name not filled in yet)"
        photos = sorted(p.name for p in TEAM_DIR.glob(f"{slug}.*")) if TEAM_DIR.is_dir() else []
        print(f"  {index:>2}. {name:<30} slug: {slug:<28} photo: {', '.join(photos) if photos else 'none'}")


def process(photo: Path, slug: str) -> Path:
    from PIL import Image, ImageOps

    image = ImageOps.exif_transpose(Image.open(photo))  # phone photos are often stored sideways with a tag
    if image.mode in ("RGBA", "LA", "P"):  # transparent pictures get a white background
        rgba = image.convert("RGBA")
        white = Image.new("RGB", rgba.size, (255, 255, 255))
        white.paste(rgba, mask=rgba.split()[-1])
        image = white
    image = image.convert("RGB")
    side = min(image.size)
    # keep the upper part of the picture (centering 0.5, 0.4): faces are rarely at the bottom
    left = (image.width - side) // 2
    top = int((image.height - side) * 0.4)
    square = image.crop((left, top, left + side, top + side)).resize((SIZE, SIZE), Image.LANCZOS)
    TEAM_DIR.mkdir(parents=True, exist_ok=True)
    for old in TEAM_DIR.glob(f"{slug}.*"):
        old.unlink()  # one photo per member, whatever its extension was
    target = TEAM_DIR / f"{slug}.jpg"
    square.save(target, "JPEG", quality=86, optimize=True, progressive=True)
    return target


def add_member(name: str, role_en: str) -> None:
    data = members()
    slug = slugify(name)
    entry = {"slug": slug, "name": name, "role": {"en": role_en, "nl": "", "fr": "", "es": ""}, "email": ""}
    data.append(entry)
    TEAM_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Added {name} to team.json (slug '{slug}'). Fill in the Dutch, French and Spanish role there.")


def main(argv: list[str]) -> int:
    if TEAM_FILE.exists():
        list_members()
    if len(argv) >= 2:
        query, photo = argv[0], Path(argv[1])
    elif len(argv) == 1:
        query, photo = input("Which member (number, name or slug)? ").strip(), Path(argv[0])
    else:
        query, photo = (
            input("Which member (number, name or slug)? ").strip(),
            Path(input("Path to the photo: ").strip()),
        )
    found = find_member(query)
    if found is None:
        print(f"No team member matches {query!r}.")
        answer = input(
            "Type a role in English to add this person now (e.g. 'Chief medical officer'), or Enter to stop: "
        )
        if not answer.strip():
            return 1
        add_member(query.strip(), answer.strip())
        found = find_member(slugify(query.strip()))
    index, entry = found
    if not photo.is_file():
        print(f"There is no photo at {photo}")
        return 1
    slug = entry.get("slug") or f"member-{index + 1}"
    target = process(photo, slug)
    print(f"Photo saved: {target.relative_to(ROOT)} ({target.stat().st_size // 1024} KB)")
    print("Done. Open or refresh the About page (Ctrl+Shift+R) to see it.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
