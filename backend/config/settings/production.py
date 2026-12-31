"""Production / demo server. Fails fast on unsafe configuration."""

import os

from .base import *  # noqa: F401,F403,F405
from .base import ALLOWED_HOSTS, SECRET_KEY

if not os.environ.get("SECRET_KEY") or SECRET_KEY.startswith("insecure-"):
    raise RuntimeError("SECRET_KEY must be set in production")
if "*" in ALLOWED_HOSTS or not ALLOWED_HOSTS:
    raise RuntimeError("ALLOWED_HOSTS must list explicit hosts in production")

DEBUG = False
DEMO_MODE = os.environ.get("DEMO_MODE", "0") == "1"
CSRF_COOKIE_SECURE = True
SESSION_COOKIE_SECURE = True
SECURE_SSL_REDIRECT = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
SESSION_ENGINE = "django.contrib.sessions.backends.cache"  # no DB sessions for the public site
