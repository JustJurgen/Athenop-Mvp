"""Base settings. Environment-specific files (local/test/production) import from here."""

import os
from datetime import timedelta
from pathlib import Path

# BASE_DIR = backend/
BASE_DIR = Path(__file__).resolve().parent.parent.parent
REPO_DIR = BASE_DIR.parent
# One folder with the logo, flags and team photos, shared by the website and the app.
BRAND_ASSETS_DIR = REPO_DIR / "frontend" / "assets"


def runtime_dir(path, what: str) -> Path:
    """A folder the app writes to while running.

    It is created here because a fresh download or clone has no `backend/var/` yet, and
    SQLite cannot create its database file inside a folder that does not exist
    ("unable to open database file").
    """
    path = Path(path)
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        from django.core.exceptions import ImproperlyConfigured

        raise ImproperlyConfigured(f"Cannot create the {what} folder '{path}': {exc}") from exc
    return path


def env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


SECRET_KEY = os.environ.get(
    "SECRET_KEY",
    # Local-demo-only fallback. Production MUST set SECRET_KEY (checked in production.py).
    "insecure-local-demo-key-change-me-7c1e9a40-22b4-4c8e-8e51-6a0d3f2b7c10",
)
DEBUG = env_bool("DEBUG", True)
ALLOWED_HOSTS = [
    h.strip() for h in os.environ.get("ALLOWED_HOSTS", "localhost,127.0.0.1,[::1]").split(",") if h.strip()
]

# Product ------------------------------------------------------------------
PRODUCT_NAME = "AthenOp"
PRODUCT_TAGLINE = "Health without borders. Patient-controlled by default."
PRODUCT_VERSION = "0.1.0-mvp"
DEMO_MODE = env_bool("DEMO_MODE", True)
DEMO_BANNER = "DEMO - FICTIONAL DATA - NOT FOR CLINICAL USE"
DEMO_PASSWORD = os.environ.get("DEMO_PASSWORD", "AthenOp-Demo-2026!")
CHALLENGE_TTL_SECONDS = env_int("CHALLENGE_TTL_SECONDS", 300)
REQUEST_MAX_DAYS = 366

# Flet app location (for the website's "Try the demo" buttons) -------------------
FLET_APP_URL = os.environ.get("FLET_APP_URL", "http://127.0.0.1:8550/app")

# Applications ---------------------------------------------------------------
DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]
THIRD_PARTY_APPS = ["rest_framework", "knox", "corsheaders"]
LOCAL_APPS = [
    "apps.accounts",
    "apps.organisations",
    "apps.patients",
    "apps.documents",
    "apps.consent",
    "apps.verification",
    "apps.audit",
    "apps.website",
]
INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "apps.website.middleware.SecurityHeadersMiddleware",
    "apps.website.middleware.ApiErrorJsonMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.website.middleware.LanguageMiddleware",
]

ROOT_URLCONF = "config.urls"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.website.context_processors.site",
            ],
        },
    }
]
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "accounts.User"

# Database ---------------------------------------------------------------------
# Default: zero-config SQLite for the local demo. Set DATABASE_URL for PostgreSQL, e.g.
#   DATABASE_URL=postgres://athenop:secret@db:5432/athenop
_database_url = os.environ.get("DATABASE_URL", "")
if _database_url.startswith(("postgres://", "postgresql://", "mysql://", "sqlite:///")):
    import dj_database_url  # noqa: E402

    DATABASES = {"default": dj_database_url.parse(_database_url, conn_max_age=60)}
    if "postgresql" in DATABASES["default"].get("ENGINE", ""):
        DATABASES["default"]["OPTIONS"] = {"pool": True}
    if DATABASES["default"]["ENGINE"] == "django.db.backends.sqlite3" and DATABASES["default"]["NAME"] not in (
        "",
        ":memory:",
    ):
        runtime_dir(Path(DATABASES["default"]["NAME"]).parent, "database")
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": runtime_dir(BASE_DIR / "var", "database") / "db.sqlite3",
            "OPTIONS": {"timeout": 20},
        }
    }

# Passwords and tokens ------------------------------------------------------------
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
PASSWORD_RESET_TIMEOUT = 60 * 60

MAX_QR_PHOTO_BYTES = 5 * 1024 * 1024  # a photo of a QR code, for the scan-from-photo step
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["knox.auth.TokenAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],  # deny by default
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "EXCEPTION_HANDLER": "apps.website.exceptions.exception_handler",
    "UNAUTHENTICATED_USER": None,
    "TEST_REQUEST_DEFAULT_FORMAT": "json",
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {"anon": "60/min", "user": "600/min", "qr_decode": "60/min"},
}
REST_KNOX = {
    "TOKEN_TTL": timedelta(hours=8),
    "AUTO_REFRESH": False,
    "AUTH_HEADER_PREFIX": "Token",
    "SECURE_HASH_ALGORITHM": "hashlib.sha512",
    "TOKEN_KEY_LENGTH": 15,
}

# Login throttling (per account is primary: the server sees the Flet server's IP for every app user)
LOGIN_MAX_FAILURES_PER_ACCOUNT = env_int("LOGIN_MAX_FAILURES_PER_ACCOUNT", 8)
LOGIN_WINDOW_SECONDS = env_int("LOGIN_WINDOW_SECONDS", 900)
LOGIN_MAX_FAILURES_PER_IP = env_int("LOGIN_MAX_FAILURES_PER_IP", 60)

# CORS: only needed if a browser-based client calls the API directly (off by default)
CORS_ALLOWED_ORIGINS = [o for o in os.environ.get("CORS_ALLOWED_ORIGINS", "").split(",") if o]
CORS_URLS_REGEX = r"^/api/.*$"

# Static files / private storage -------------------------------------------------
STATIC_URL = "/static/"
STATIC_ROOT = runtime_dir(BASE_DIR / "var" / "static", "static files")
STATICFILES_DIRS = [BASE_DIR / "static", BRAND_ASSETS_DIR]
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}
PRIVATE_STORAGE_ROOT = runtime_dir(
    os.environ.get("PRIVATE_STORAGE_ROOT", BASE_DIR / "var" / "private_documents"), "private document"
)
MAX_UPLOAD_BYTES = env_int("MAX_UPLOAD_BYTES", 5 * 1024 * 1024)

# Security ------------------------------------------------------------------------
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_NAME = "athenop_csrftoken"
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "same-origin"
SESSION_COOKIE_NAME = "athenop_sessionid"
DATA_UPLOAD_MAX_MEMORY_SIZE = MAX_UPLOAD_BYTES + 1024 * 1024

# Time --------------------------------------------------------------------------
USE_TZ = True
TIME_ZONE = "Europe/Brussels"
LANGUAGE_CODE = "en"
LANGUAGES = [("en", "English"), ("nl", "Nederlands"), ("fr", "Français"), ("es", "Español")]
USE_I18N = True

# Cache / logging ------------------------------------------------------------------
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"simple": {"format": "{asctime} {levelname} {name}: {message}", "style": "{"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "simple"}},
    "loggers": {
        "django.request": {"handlers": ["console"], "level": "WARNING"},
        "apps": {"handlers": ["console"], "level": "INFO"},
    },
    "root": {"handlers": ["console"], "level": "WARNING"},
}
