# ADR-0012: Document origin is set by the server

- **Status**: accepted

## Decision
Every document has a source: `PROVIDER_ISSUED` (issuer clinic required) or `PATIENT_UPLOADED` (no clinic). The server sets it from the signed-in role; a value sent in the request is refused. Both screens show the origin in words.

## Why
"Provider-issued" is not the same as "digitally signed". Readers must be able to tell where a statement came from, and nobody can claim a clinic origin by filling in a field.
