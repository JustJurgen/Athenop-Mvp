# ADR 0001: MVP Stack Decision

- **Date:** 28 December 2026
- **Status:** Accepted
- **Participants:** Product/Architecture Lead + Dev 1, 2, 3

## Decision

For the AthenOp MVP we use Python only:

- **Backend:** Django + Django REST Framework (DRF)
- **Frontend:** Flet (web app via Uvicorn)
- **Shared code:** `athenop_shared` Python package (Pydantic, StrEnum, httpx)
- **Database:** PostgreSQL 16+
- **File storage:** Private S3-compatible storage (MinIO locally)
- **Containers:** Podman (rootless) + compose
- **Authentication:** django-rest-knox + Argon2
- **Tests/quality:** pytest + pytest-django, factory_boy, Ruff

## Why

- One language for the whole team speeds up MVP development.
- Django provides secure auth, admin, models and APIs out of the box.
- Flet lets us build screens in pure Python without HTML/JS.
- FHIR and Hedera adapters follow later (phase 2).

## Consequences

- No Rust/Dioxus, Axum or SQLite on-device in this phase.
- All fields and statuses are defined in `shared/` first before backend/frontend use them.
