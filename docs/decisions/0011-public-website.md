# ADR-0011: Public pages are Django templates

- **Status**: accepted

## Decision
The public website (home, how it works, for clinics, security, technology, investors & funding, about, demo) is plain server-rendered HTML with one stylesheet and one small script. No external resources, no tracking.

## Why
Search engines and accessibility work best with real HTML; the signed-in app stays in Flet.
