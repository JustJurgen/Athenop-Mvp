"""Hash chain over the audit log, and the newer reason and outcome codes.

Existing events receive their chain values in migration order (oldest first), with the append-only
triggers lifted for the duration. The triggers are re-installed at the end: on SQLite a table
remake (adding the unique constraint) drops them.
"""

import importlib

from django.db import connection, migrations, models
from django.db.models import CharField, PositiveBigIntegerField

from apps.audit.chain import HASH_LENGTH, chain_hash, digest_of
from apps.audit.services import _trigger_sql

# the operation that creates the append-only triggers (migration 0002); a module name cannot start with a digit
InstallAuditTriggers = importlib.import_module(
    "apps.audit.migrations.0002_audit_append_only_triggers"
).InstallAuditTriggers


def link_existing_events(apps, schema_editor):
    AuditEvent = apps.get_model("audit", "AuditEvent")
    sqls = _trigger_sql(connection.vendor)
    with connection.cursor() as cursor:
        for _create, drop in sqls:
            cursor.execute(drop)
    try:
        seq, prev = 0, ""
        for event in AuditEvent.objects.order_by("occurred_at", "created_at", "id").iterator():
            seq += 1
            event.seq = seq
            event.prev_hash = prev
            event.event_hash = digest_of(event)
            event.hash = chain_hash(seq, prev, event.event_hash)
            event.save()
            prev = event.hash
    finally:
        with connection.cursor() as cursor:
            for _create, drop in sqls:
                cursor.execute(drop)
            for create, _drop in sqls:
                cursor.execute(create)


def do_nothing(apps, schema_editor):
    pass  # removing the chain columns is not a supported direction


class Migration(migrations.Migration):
    dependencies = [("audit", "0002_audit_append_only_triggers")]

    operations = [
        migrations.AddField(
            model_name="auditevent",
            name="seq",
            field=PositiveBigIntegerField(editable=False, null=True),
        ),
        migrations.AddField(
            model_name="auditevent",
            name="prev_hash",
            field=CharField(blank=True, default="", editable=False, max_length=HASH_LENGTH, null=True),
        ),
        migrations.AddField(
            model_name="auditevent",
            name="event_hash",
            field=CharField(editable=False, max_length=HASH_LENGTH, null=True),
        ),
        migrations.AddField(
            model_name="auditevent",
            name="hash",
            field=CharField(editable=False, max_length=HASH_LENGTH, null=True),
        ),
        migrations.RunPython(link_existing_events, do_nothing),
        migrations.AlterField(
            model_name="auditevent",
            name="seq",
            field=PositiveBigIntegerField(editable=False),
        ),
        migrations.AlterField(
            model_name="auditevent",
            name="prev_hash",
            field=CharField(blank=True, default="", editable=False, max_length=HASH_LENGTH),
        ),
        migrations.AlterField(
            model_name="auditevent",
            name="event_hash",
            field=CharField(editable=False, max_length=HASH_LENGTH),
        ),
        migrations.AlterField(
            model_name="auditevent",
            name="hash",
            field=CharField(editable=False, max_length=HASH_LENGTH),
        ),
        migrations.AddConstraint(
            model_name="auditevent",
            constraint=models.UniqueConstraint(fields=["seq"], name="audit_event_seq_unique"),
        ),
        # the reason and outcome codes grew since migration 0001: keep the schema in step with the model
        migrations.AlterField(
            model_name="auditevent",
            name="outcome",
            field=CharField(
                choices=[("SUCCESS", "SUCCESS"), ("DENIED", "DENIED"), ("UNKNOWN", "UNKNOWN")],
                default="SUCCESS",
                max_length=10,
            ),
        ),
        migrations.AlterField(
            model_name="auditevent",
            name="reason",
            field=CharField(
                blank=True,
                choices=[
                    ("GRANT_VALID", "GRANT_VALID"),
                    ("CHALLENGE_NOT_FOUND", "CHALLENGE_NOT_FOUND"),
                    ("CHALLENGE_ALREADY_USED", "CHALLENGE_ALREADY_USED"),
                    ("CHALLENGE_EXPIRED", "CHALLENGE_EXPIRED"),
                    ("GRANT_REVOKED", "GRANT_REVOKED"),
                    ("GRANT_EXPIRED", "GRANT_EXPIRED"),
                    ("WRONG_CLINICIAN", "WRONG_CLINICIAN"),
                    ("NO_ACTIVE_MEMBERSHIP", "NO_ACTIVE_MEMBERSHIP"),
                    ("INTEGRITY_FAILED", "INTEGRITY_FAILED"),
                    ("SIGNATURE_INVALID", "SIGNATURE_INVALID"),
                    ("REQUEST_REFUSED", "REQUEST_REFUSED"),
                    ("NO_VALID_GRANT", "NO_VALID_GRANT"),
                    ("GRANT_NOT_ACTIVE", "GRANT_NOT_ACTIVE"),
                    ("SERVICE_UNAVAILABLE", "SERVICE_UNAVAILABLE"),
                ],
                default="",
                max_length=40,
            ),
        ),
        InstallAuditTriggers(),
    ]
