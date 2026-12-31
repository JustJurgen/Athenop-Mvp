# ADR-0005: How a clinic is allowed to find a patient

- **Status**: accepted

## Decision
Through `PatientLink`: a row that says "this clinic knows this patient", with the clinic's own reference. Without an ACTIVE link a clinic cannot find the patient at all; the API answers 404.

## Why
It makes the "wrong clinic" rule enforceable and auditable instead of relying on a filter that can be forgotten.
