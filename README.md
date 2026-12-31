# AthenOp - MVP

Patient-controlled identity, consent and evidence layer for health documents. One document, one clinician, one purpose, one period - and a record of every step that the patient can see and revoke.

Built from the *AthenOp MVP Developer Blueprint v3.0*. All demonstration data is fictional. **Not for clinical use.**

## Run everything with one command

```bash
./start.sh            # website + API + app in the browser (installs on first run, then opens the browser)
./start.sh --reset    # also reset the fictional demo data
./start.sh --check    # install, then run the test suite and exit
```

Needs Python 3.12 or newer only (tested with 3.12 and 3.14). The command creates `.venv`, installs the pinned requirements, creates `backend/var/`, migrates the database, seeds the demo and starts:

| What | Where |
| --- | --- |
| Website + demo landing | http://127.0.0.1:8000/ |
| App (Flet, in the browser) | http://127.0.0.1:8550/app/ |
| API health | http://127.0.0.1:8000/health/ |
| Django admin (platform admin, demo only) | http://127.0.0.1:8000/admin/ |

Demo accounts (password `AthenOp-Demo-2026!`, change with `DEMO_PASSWORD`): `patient@demo.test` (Alex Example), `clinician@demo.test` (Dr. Sam Example), `admin@demo.test` (Robin Example, clinic admin). Clinic B accounts (`kim@`, `jo@`) exist to show refusals. The platform admin `platform@demo.test` is created only by the local launcher.

### The five-minute demo

1. Clinician: request the medication list for Alex Example (one document, one purpose, one expiry).
2. **Switch role** to the patient: approve the request.
3. Permissions: show a verification code (one-time, five minutes) and copy its token.
4. **Switch role** to the clinician: Verify, paste the token, **VERIFIED** - only the permitted item is shown.
5. Patient: show a second code, then **Revoke** the permission.
6. Clinician: verify the second code: **DENIED - the patient has withdrawn this permission.**
7. Patient: Activity lists every event. Clinic admin: "Clinic events" shows the append-only trail.

### If a step fails

The launcher ends with `ERROR: this step failed with exit code ...` and names the step. The lines just above it come from that step and explain the cause. Two common ones:

- `unable to open database file`: the folder for the database cannot be created. By default that is `backend/var/`, which the launcher creates itself; check that the project folder is writable, or point `DATABASE_URL` somewhere else.
- `Address already in use` on port 8000 or 8550: another copy is running. Stop it (Ctrl+C in its terminal), or choose other ports with `ATHENOP_API_PORT` and `ATHENOP_APP_PORT`.

`./start.sh --check` walks the same start steps as a real first run (migrate, demo data, static files) and then runs the test suite, so it shows whether a fresh download can start.

## What is inside

```
athenop/
├── run.py, start.sh        one-command launcher
├── shared/athenop_shared   contract: enums, pure rules, view models, Pydantic schemas, async ApiClient
├── backend/                Django LTS + DRF + knox (Argon2), apps: accounts, organisations, patients,
│                           documents, consent, verification, audit, website (public pages)
├── frontend/athenop_app    Flet 1.x app: web (ASGI), iOS, Android, desktop from one code base
├── tests/integration       whole journey through the shared ApiClient against a live server
├── docs/decisions          architecture decision records (ADR-0001 .. ADR-0013)
└── infra/                  Containerfiles, compose file and Caddyfile for the demo server
```

Database: SQLite by default (zero configuration). Set `DATABASE_URL=postgres://user:pass@host:5432/athenop` for PostgreSQL.

## Tests

```bash
.venv/bin/python -m pytest          # 102 tests: pure rules, contract, API (T01-T25), website, live journey
.venv/bin/ruff check . && .venv/bin/ruff format --check .
.venv/bin/python scripts/journey_smoke.py   # the same journey over HTTP against the running demo
```

Coverage of the blueprint's acceptance tests: T01-T25 are implemented in `backend/apps/consent/tests/test_journey.py`, `test_login.py`, `shared/tests/*`, `frontend/tests/test_client.py` and `tests/integration/test_journey_live.py`. T22 (frontend has no Django) is enforced by `frontend/pyproject.toml`: the app depends only on `flet`, `httpx`, `segno` and `athenop_shared` (no Django, no database driver). T25 (origin shown in words) is visible on every document card.

## Security controls in this version

- Deny by default; every endpoint authenticates and checks role, organisation, ownership and consent.
- Other people's records answer **404**, never 403, so existence is never revealed.
- Argon2 passwords; expiring knox tokens stored hashed; sign-in throttled per account and per address with identical error messages. After eight failed attempts an account pauses for 15 minutes; retrying does not extend that, and `./start.sh --reset` clears it at once.
- One-time QR tokens (256-bit, SHA-256 stored, 5 minutes, consumed only on VERIFIED); the QR contains no patient data.
- Document bytes live in private storage, are delivered only after a live permission check, and their checksum is re-verified before every disclosure.
- Audit log is append-only in Python **and** in the database (UPDATE/DELETE triggers). Refusals are audited too.
- Content-Security-Policy without external resources, no click-jacking, HSTS in production, security headers on every response.

Not claimed: clinical use, digital signatures, completed compliance review, camera scanning, medical-device functions. See the website's *Security & privacy* page.

## Mobile builds (iOS / Android)

The app code is platform-neutral and the project is configured for packaging (`frontend/main.py` entry point,
`[tool.flet]` with Android package `eu.athenop.app`, iOS bundle `eu.athenop.app`, INTERNET permission).

```bash
cd frontend
flet build apk --yes     # Android (Flet installs the Flutter SDK automatically)
flet build ipa --yes     # iOS (macOS + Xcode + signing)
flet build web           # optional static web bundle (the launcher serves the app via ASGI instead)
```

Prerequisites that Flet does not install for you: **Android SDK 36 with Build-Tools** (Android Studio or
`sdkmanager "platforms;android-36" "build-tools;36.0.0"`) and JDK 17 for Android; Xcode for iOS.
Set `ATHENOP_API_URL` at build time to the public API address (for example `https://demo.example.org`);
packaged apps call that backend directly, so it must serve HTTPS with a valid certificate.

Status of this delivery: the browser app is verified end-to-end in Chromium (see the screenshots in
`docs/screenshots/`). The iOS and Android builds were configured but **not executed** in the build
sandbox (no Android SDK / Xcode available there). Run the commands above on a machine with the SDKs.

## Production notes

- `DJANGO_SETTINGS_MODULE=config.settings.production` requires `SECRET_KEY` and explicit `ALLOWED_HOSTS`, and enables HSTS, secure cookies and the SSL redirect behind a proxy.
- Demo and pilot environments must never share a database, storage bucket, domain or secrets.
- Before any real patient data: GDPR roles and lawful basis, DPIA, professional secrecy, patient matching, an independent security review, and a pilot contract. See `docs/decisions/` and the blueprint, section 15.
