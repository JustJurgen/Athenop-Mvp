# ADR-0006: How clinician and clinic identity is verified

- **Status**: accepted for the demo; open for the pilot

## Decision
Demo: email and password (Argon2), an active `Membership` in an `Organisation`, sign-in throttling. Pilot: professional identity must come from a reviewed source (for example a notified eID or a professional registry) behind an identity adapter; the membership model stays.

## Why
In the demo the risk is a fictional record; in a pilot it is a real one. The adapter boundary lets the pilot choose the national process without changing the consent model.
