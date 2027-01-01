"""Template tags for the website texts: {% t "key" %} and {{ key|t:lang }}."""

from apps.website.translations import translate
from django import template

register = template.Library()


@register.simple_tag(takes_context=True)
def t(context, key: str, **placeholders) -> str:
    """Text in the visitor's language: {% t "home.hero.h1" %} or {% t "k" n=3 %}."""
    request = context.get("request")
    return translate(getattr(request, "LANGUAGE_CODE", None), key, **placeholders)


@register.filter
def tl(key: str, language: str) -> str:
    """For keys that come from data: {{ item.title|tl:SITE.lang }}."""
    return translate(language, key)
