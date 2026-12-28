# AthenOp MVP

AthenOp is a patient-controlled consent and evidence layer. This MVP builds one safe vertical slice with fictional data only:

**Patient approves → Clinician verifies → Patient revokes → The next check is DENIED.**

> This is a proposed implementation guide, not a legal or compliance certification. Do not use real patient data in the demo.

## Stack (MVP)

- Python 3.12+
- Backend: Django 5.2 + Django REST Framework + django-rest-knox + Argon2
- Frontend: Flet (not built yet; `frontend/` is a placeholder)
- Shared package: `athenop_shared` (Pydantic, StrEnum, httpx)
- Database: SQLite for local dev by default; PostgreSQL 16+ via environment variables
- CI: GitHub Actions + Ruff + pytest
- Containers later: Podman + compose (PostgreSQL + MinIO)

See `docs/decisions/0001-stack.md` for the stack decision.

## Current status

### Works now

- `shared/`: `athenop_shared` package with:
    - Enums: `Purpose`, `RequestStatus`, `GrantStatus`, `Decision`, `ErrorCode`
    - Pydantic schemas for login, patients, access requests, decisions, consent grants, verification challenges and results
    - `ApiClient` (httpx) with methods for login, list_patients, create_access_request, decide_access_request, list_consents, create_challenge, verify
- `backend/`: Django project with:
    - `GET /api/health`
    - `POST /api/auth/login` (Knox token + expiry)
    - `GET /api/me` (requires token)
    - Argon2 password hashing and email login backend
    - 4 passing tests in `backend/tests/test_auth.py`
- GitHub Actions CI: Ruff lint, shared import check, backend pytest

### Not built yet

- Core consent models and services (`Organisation`, `Membership`, `PatientProfile`, `PatientLink`, `Document`, `AccessRequest`, `ConsentGrant`, `VerificationChallenge`, `AuditEvent`)
- REST APIs for patients, access requests, decisions, consents, QR challenge creation and verification
- Flet frontend screens
- Podman compose environment (PostgreSQL + MinIO) and demo seed data
- Public website / interactive demo
- ADRs 0002–0012 from the blueprint

## Repository layout

```text
backend/              Django backend (accounts app, settings, tests)
frontend/             Flet frontend (placeholder for now)
shared/               athenop_shared Python package
docs/decisions/       Architecture Decision Records (ADR 0001 exists)
tests/                placeholder for cross-project tests
.github/workflows/    GitHub Actions CI
```
