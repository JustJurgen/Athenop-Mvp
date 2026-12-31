# ADR-0013: SQLite for the local demo, PostgreSQL in production

- **Status**: accepted

## Decision
The one-command demo uses SQLite so a laptop needs nothing else. `DATABASE_URL=postgres://...` switches to PostgreSQL with connection pooling. All constraints, indexes and the append-only audit triggers are written for both vendors.

## Why
Zero friction for evaluators; the blueprint's production target stays PostgreSQL.
