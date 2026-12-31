# ADR-0003: Who shows the QR code and who scans it

- **Status**: accepted

## Decision
The patient shows the code; the clinician who made the request uses it while signed in. In this version the clinician pastes the token shown under the code; camera scanning is a later step.

## Why
Only the clinician named on the request can turn a code into a result (checked server-side), and the code itself carries no patient data.
