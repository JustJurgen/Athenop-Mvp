"""The team on the About page, kept in `team.json` so it can be edited without code.

To add or change a team member, edit `team.json` and (optionally) drop a photo named
`<slug>.jpg`, `.jpeg`, `.png` or `.webp` into `frontend/assets/team/`. A member without a
photo gets an initials placeholder; a member without a name is shown as "to be announced"
in the visitor's language. The role is written in all four languages.
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

from apps.website.branding import team_photo_url
from apps.website.translations import DEFAULT, LANGUAGE_CODES

TEAM_FILE = Path(__file__).resolve().parent / "team.json"


STOP_WORDS = frozenset(
    # small words that should not make up a placeholder's initials (four languages)
    (
        "a an and the of for to in on en van voor de het een op te "
        "la le les et à pour un une des du el y para los las del"
    ).split()
)


def _initials(text: str) -> str:
    """Two capitals for a member without a name or photo: the role's first two real words, without accents."""
    plain = "".join(ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch))
    words = [w for w in re.split(r"[\s\-/()]+", plain) if w]
    if len(words) > 2:  # a role: "Délégué à la protection des données" gives DP, not DÀ
        words = [w for w in words if w.lower() not in STOP_WORDS]
    return "".join(w[0] for w in words[:2]).upper() or "?"


def team_members(language: str) -> list[dict]:
    """The team for the About page, in `language`, ready for the template."""
    members = []
    for index, entry in enumerate(json.loads(TEAM_FILE.read_text(encoding="utf-8"))):
        slug = str(entry.get("slug") or f"member-{index + 1}").strip()
        name = str(entry.get("name") or "").strip()
        roles = entry.get("role") or {}
        role = str(roles.get(language) or roles.get(DEFAULT) or "").strip()
        members.append(
            {
                "slug": slug,
                "name": name,
                "role": role,
                "initials": _initials(name or role),
                "email": str(entry.get("email") or "").strip(),
                "photo": team_photo_url(slug),
                "tone": index % 3,
            }
        )
    return members


def team_problems() -> list[str]:
    """What is wrong with team.json, for the test suite (an empty list means the file is valid)."""
    try:
        data = json.loads(TEAM_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"team.json cannot be read: {exc}"]
    problems = []
    for index, entry in enumerate(data, start=1):
        roles = entry.get("role") or {}
        missing = [code for code in LANGUAGE_CODES if not str(roles.get(code) or "").strip()]
        if missing:
            problems.append(f"entry {index}: role missing for {', '.join(missing)}")
    return problems
