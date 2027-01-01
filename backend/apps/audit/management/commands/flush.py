"""`flush` is a test/maintenance command. The audit table refuses DELETE, so the flush runs
inside the audit maintenance window (triggers lifted, then restored). Nothing else changes.
"""

from apps.audit.services import audit_maintenance
from django.core.management.commands.flush import Command as FlushCommand


class Command(FlushCommand):
    def handle(self, **options):
        with audit_maintenance():
            return super().handle(**options)
