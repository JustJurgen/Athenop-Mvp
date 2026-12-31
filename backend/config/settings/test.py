"""CI and `pytest`. Fast hashers, demo mode on, throttling off (the service-level throttle is tested itself)."""

from .base import *  # noqa: F401,F403,F405

DEBUG = False
SECRET_KEY = "test-only-not-a-secret"
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]  # tests only: Argon2 is too slow for CI
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
DEMO_MODE = True
PRIVATE_STORAGE_ROOT = runtime_dir(BASE_DIR / "var" / "test_private", "test document")  # noqa: F405
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
REST_FRAMEWORK = {**REST_FRAMEWORK, "DEFAULT_THROTTLE_CLASSES": []}  # noqa: F405
