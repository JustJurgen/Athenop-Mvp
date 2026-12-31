"""Local development and the one-command demo. DEBUG on, demo data allowed."""

from .base import *  # noqa: F401,F403,F405

DEBUG = True
# The Flet web client connects from the browser; the API is reached server-to-server or from
# packaged mobile apps on the LAN. Any host is acceptable for a local demo only.
ALLOWED_HOSTS = ["*"]
