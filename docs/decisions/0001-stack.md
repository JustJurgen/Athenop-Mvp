# ADR-0001: Python stack - Django backend, Flet app, shared contract package

- **Status**: accepted (December 2026)
- **Deciders**: product lead

## Decision
One code base in Python 3.12: Django LTS + Django REST Framework for the API and the public website; Flet (Flutter) for the app on web, iOS, Android and desktop; a small shared package `athenop_shared` with the enums, pure rules, view models, Pydantic schemas and the async API client.

## Why
Three developers can build and review one language. The same Flet code runs in the browser (served as ASGI, no CDN) and is packaged for iOS and Android, which is what the first demo needs. Business rules live in one place and are tested as pure functions.

## Consequences
- The app depends only on `flet`, `httpx`, `segno` and `athenop_shared`; it never imports Django or a database driver (T22).
- The mobile app deliberately avoids compiled packages (no pydantic-core): the app parses JSON with standard-library dataclasses, and the backend validates with Pydantic. A contract test keeps both in step (T23).
- A later Rust/Dioxus/Axum implementation can keep the same JSON contract.
