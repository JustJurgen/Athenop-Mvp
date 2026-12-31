"""Database-level append-only enforcement for audit_auditevent (T21).

SQLite: BEFORE UPDATE / BEFORE DELETE triggers that RAISE(ABORT).
PostgreSQL: one trigger function on UPDATE OR DELETE.
The `seed_demo --reset` command lifts these inside one transaction and restores them.
"""

from django.db import connection, migrations
from django.db.migrations.operations.base import Operation

from apps.audit.services import _trigger_sql


class InstallAuditTriggers(Operation):
    reversible = True
    reduces_to_sql = False

    def state_forwards(self, app_label, state):
        pass  # no model state changes: the triggers live only in the database

    def database_forwards(self, app_label, schema_editor, from_state, to_state):
        sqls = _trigger_sql(connection.vendor)
        with schema_editor.connection.cursor() as cursor:
            for create, drop in sqls:
                cursor.execute(drop)
                cursor.execute(create)

    def database_backwards(self, app_label, schema_editor, from_state, to_state):
        sqls = _trigger_sql(connection.vendor)
        with schema_editor.connection.cursor() as cursor:
            for _create, drop in sqls:
                cursor.execute(drop)

    def describe(self):
        return "Install append-only triggers on audit_auditevent"


class Migration(migrations.Migration):
    dependencies = [("audit", "0001_initial")]

    operations = [InstallAuditTriggers()]
