# ADR-0004: What consent means

- **Status**: accepted

## Decision
A permission (ConsentGrant) exists only after an explicit approval and covers exactly one document, one clinician, one clinic, one purpose and one period. Default expiry is what the clinician asked for (1 hour to 366 days; the demo uses 72 hours). A verification code lives 5 minutes and works once. Revoke takes effect immediately; there is no cache. Audit events are kept for the life of the installation; the demo reset starts a new generation and records that.

## Why
Narrow, time-limited, revocable consent is the product. Broad or standing permissions are refused by design.
