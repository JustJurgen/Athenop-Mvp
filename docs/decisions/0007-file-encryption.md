# ADR-0007: File encryption and key management

- **Status**: open (MVP: private storage + checksum)

## Decision now
Document bytes are stored outside the database in a private directory (or a private S3-compatible bucket in production) under opaque keys, never under public URLs, and delivered only after a live permission check. A SHA-256 checksum is recalculated before every disclosure.

## Still to decide before a pilot
Encryption at rest and per-tenant keys, key rotation, and the backup and restore rehearsal with the clinic's privacy officer.
