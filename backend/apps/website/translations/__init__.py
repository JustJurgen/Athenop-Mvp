"""Website texts in four languages.

English is the source and the default. Every visible text on the website is a key in
`en.STRINGS`; the other language files translate the same keys. `translate()` never
returns an empty text: a missing translation falls back to the English text.

    from apps.website.translations import translate
    translate("nl", "nav.how")            # "Hoe het werkt"
    translate("nl", "home.facts.tests.t", n=102)   # "{n}" placeholders are filled

Add a text: put the key in `en.py`, add it to the other three files, use `{% t "key" %}`
in a template. A test refuses any key that is missing or empty in a language.
"""

from __future__ import annotations

from . import en, es, fr, nl

DEFAULT = "en"
TABLES = {"en": en.STRINGS, "nl": nl.STRINGS, "fr": fr.STRINGS, "es": es.STRINGS}
LANGUAGE_CODES = tuple(TABLES)
LANGUAGE_NAMES = {"en": "English", "nl": "Nederlands", "fr": "Français", "es": "Español"}


def is_language(code: str | None) -> bool:
    return code in TABLES


def translate(language: str | None, key: str, **placeholders) -> str:
    """Text for `key` in `language`, falling back to English, then to the key itself.

    The last fallback only happens for a key that is missing everywhere; the test suite
    refuses that case for every key a template or the content uses.
    """
    text = TABLES.get(language or DEFAULT, {}).get(key) or TABLES[DEFAULT].get(key) or key
    for name, value in placeholders.items():
        text = text.replace("{" + name + "}", str(value))
    return text
