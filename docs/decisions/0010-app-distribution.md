# ADR-0010: How the app reaches users

- **Status**: accepted

## Decision
In the browser the Flet app is served from our own server as an ASGI application with `no_cdn=True` (every asset is same-origin). The same Python code is packaged for iOS and Android with `flet build ipa` / `flet build apk`.

## Why
One code base, no install for the clinician in the browser, and a native app for patients who prefer their phone.
