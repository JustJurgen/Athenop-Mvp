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
├── frontend/assets         logo, app icon, splash, SVG flags, team photos (shared by website and app)
├── tests/integration       whole journey through the shared ApiClient against a live server
├── docs/decisions          architecture decision records (ADR-0001 .. ADR-0013)
└── infra/                  Containerfiles, compose file and Caddyfile for the demo server
```

Database: SQLite by default (zero configuration). Set `DATABASE_URL=postgres://user:pass@host:5432/athenop` for PostgreSQL.

## Branding, languages and team: replace files, not code

Everything visual that you may want to change later lives in one folder, `frontend/assets/`. The website and
the app both read it; nothing is drawn into the code.

| What you want to change | Put this file | Then |
| --- | --- | --- |
| Logo (website header and footer, app start screen, app bar, sign-in screen) | `frontend/assets/branding/logo.png` (or `.webp`, `.jpg`, `.jpeg`; square, navy background) | Run `.venv/bin/python scripts/make_brand_assets.py` |
| App icon, splash screen, website favicons, browser-tab icon, "Add to home screen" icons | generated from the logo by the same script | - |
| The first screen a browser shows while the app loads | generated from the logo by the same script (`frontend/assets/index.html`, derived from Flet's own page) | - |
| Team photo (About us) | `frontend/assets/team/<slug>.jpg` (or `.jpeg`, `.png`, `.webp`), where `<slug>` is the member's `slug` in `team.json` | Nothing: the About page reads the folder on every visit, so a refresh shows the photo. Without a photo the card shows neat initials |
| Team members (name, role, e-mail) | `backend/apps/website/team.json` (see below) | Nothing |

`backend/apps/website/team.json` is a list with one object per member; only `slug` and `role` are required:

```json
{
  "slug": "jurgen-paulus",
  "name": "Jurgen Paulus",
  "role": { "en": "Founder and venture lead", "nl": "Oprichter en venture lead", "fr": "Fondateur", "es": "Fundador" },
  "email": "jurgen@example.org"
}
```

- `slug`: unique; also the file name of the photo (`frontend/assets/team/jurgen-paulus.jpg`).
- `name`: leave it empty (`""`) for a member who is not announced yet; the card then says "To be announced".
- `role`: all four languages; the website shows the visitor's language and falls back to English.
- `email`: optional; shown as a link only when filled in.

The test suite checks the file (missing roles, unreadable JSON), so a typo shows up in `pytest`.

**Adding a photo takes one command** (it turns the picture upright, crops it to a square, resizes it to 640 x 640
and saves it under the right name):

```bash
.venv/bin/python scripts/add_team_photo.py                   # it lists the team and asks who and which photo
.venv/bin/python scripts/add_team_photo.py 1 ~/Pictures/jurgen.jpg
.venv/bin/python scripts/add_team_photo.py "Jurgen Paulus" jurgen.jpg
```

Dropping the picture into `frontend/assets/team/` yourself works too: any file name that reads the same as the
slug is found (`Jurgen Paulus.JPG`, `jurgen_paulus.png`, ...). A photo for a person who is not in `team.json` yet
is added by the script in the same run. The team is shown three per row on a desktop, two on a tablet, one per
row on a phone.

The brand colours are defined once as CSS variables in `backend/static/website/site.css` and as constants in
`frontend/athenop_app/config.py` (`#10243A` navy, `#8EE7C6` mint, `#F8F8F8` white).

The website and the app are in English (default, `/`), Dutch (`/nl/`), French (`/fr/`) and Spanish (`/es/`).
The choice is remembered in the cookie `athenop_lang`. Every visible text is a translation key; add or change a
text in `backend/apps/website/translations/{en,nl,fr,es}.py` (website) or `frontend/athenop_app/i18n.py` (app).
A missing text falls back to English, never to an empty string or a raw key; the tests check that all four
files have the same keys. The language switcher uses SVG flags from `frontend/assets/flags/`.
The app takes `?lang=nl` and opens straight into a demo role with `?role=patient`, `?role=clinician` or
`?role=admin` (demo mode only).

## Tests

```bash
.venv/bin/python -m pytest          # 280 tests: pure rules, contract, API (T01-T25), website, app texts, signatures, audit chain, live journey
.venv/bin/ruff check . && .venv/bin/ruff format --check .
.venv/bin/python scripts/journey_smoke.py   # the same journey over HTTP against the running demo
```

Screenshots and report are generated too, so they always match the current house style:
`.venv/bin/python scripts/make_screenshots.py` (demo running, Playwright with Chromium) rewrites
`docs/screenshots/`, and `python3 scripts/make_report.py <output.docx> docs/screenshots` (python-docx) builds the
Dutch delivery and subsidy report from them.

Coverage of the blueprint's acceptance tests: T01-T25 are implemented in `backend/apps/consent/tests/test_journey.py`, `test_login.py`, `shared/tests/*`, `frontend/tests/test_client.py` and `tests/integration/test_journey_live.py`. T22 (frontend has no Django) is enforced by `frontend/pyproject.toml`: the app depends only on `flet`, `httpx`, `segno` and `athenop_shared` (no Django, no database driver). T25 (origin shown in words) is visible on every document card.

## Security controls in this version

- Deny by default; every endpoint authenticates and checks role, organisation, ownership and consent.
- Other people's records answer **404**, never 403, so existence is never revealed.
- Argon2 passwords; expiring knox tokens stored hashed; sign-in throttled per account and per address with identical error messages. After eight failed attempts an account pauses for 15 minutes; retrying does not extend that, and `./start.sh --reset` clears it at once.
- One-time QR tokens (256-bit, SHA-256 stored, 5 minutes, consumed only on VERIFIED); the QR contains no patient data.
- Document bytes live in private storage and are delivered only after a live permission check.
- **Signed documents**: every document is signed (Ed25519) with the clinic's key when it is stored; the checksum and the signature are verified before every disclosure. A changed or forged document is refused (`SIGNATURE_INVALID`) and the refusal is audited. The private keys are files in private storage; only public keys are in the database.
- **Hash-chained audit log**: append-only in Python **and** in the database (UPDATE/DELETE triggers), and every event carries the hash of the previous one. The Clinic events screen recomputes the chain ("Audit chain intact" or the first broken event) and exports it.
- **Scan a photo of the code**: the clinician reads the patient's QR code from a photo (read once, never stored) or pastes it.
- Content-Security-Policy without external resources, no click-jacking, HSTS in production, security headers on every response.

Proof you can check without the server (standard library only):

```bash
python scripts/verify_audit_export.py athenop-audit-chain-2027-01-02-120000.json [--expect-head HASH]
python scripts/verify_document_signature.py receipt.json document.pdf     # needs: pip install cryptography
```

Not claimed (and the website says so): clinical use; qualified electronic signatures (the Ed25519 signature is
a technical proof of integrity and of the account that stored the bytes, not an eIDAS signature); a completed
compliance review (the compliance pack on the Security page is the working document for it); a live camera
viewfinder; medical-device functions. See the website's *Security & privacy* page.

## Mobile builds (Android / iOS)

The app code is platform-neutral. The packaging settings live in `frontend/pyproject.toml` (`[tool.flet]` with
Android package `eu.athenop.app`, iOS bundle `eu.athenop.app`, INTERNET permission), the app icon and splash
screen come from `frontend/assets/icon.png` and `splash.png` (generated from the logo), and the web server that
the browser app needs is deliberately not part of a mobile package.

A phone has no environment variables, so the backend address is written into the package at build time:

```bash
ATHENOP_API_URL=https://demo.example.org python scripts/build_mobile.py apk --arch arm64-v8a   # Android
ATHENOP_API_URL=https://demo.example.org python scripts/build_mobile.py ipa --ios-team-id XXXXXXXXXX   # iOS
```

The script builds the `athenop_shared` wheel (the Python that `flet build` downloads cannot build it from
source), writes `frontend/athenop_app/build_config.py` (generated, never committed), runs `flet build` and
prints the path of the `.apk` or `.ipa`. The backend must be reachable over HTTPS with a valid certificate,
otherwise the script refuses to build.

Prerequisites, installed by you and not by the script:

- Flutter SDK 3.50.4 on the PATH (the version Flet 1.2.3 is built against; `flutter --version`). Flet itself
  also downloads a copy into `~/flutter/3.50.4` when it is not there yet.
- JDK 17 or newer.
- Android: the Android SDK with `platforms;android-36` and `build-tools;36.0.0` (Android Studio, or
  `sdkmanager "platform-tools" "platforms;android-36" "build-tools;36.0.0"`); Flutter installs the NDK it
  needs (about 2 GB) on the first build. Count on roughly 6 GB of free disk and 10 to 20 minutes.
- iOS: a Mac with Xcode and a signing team.

Status of this delivery (January 2027): the Android build was taken through end to end in a constrained build
sandbox (10 GB of disk, 8 GB of memory, no swap). Everything up to the native compilation step works: the
Python app is packaged, the Flutter project and its dependencies resolve, the NDK is installed and every plugin
configures. The last steps (compiling the small native library that `path_provider_android` and
`shared_preferences_android` contain, then assembling the APK) did not fit in that sandbox, so **no APK was
produced and the app has not been run on a phone**. On a machine with the prerequisites above and about 10 GB
free, the single `build_mobile.py` command is the whole procedure; its first run downloads roughly 4 GB.
The golden flow (request, VERIFIED, revoke, DENIED) is verified at phone size in the browser in English and
Dutch with the same code a packaged app runs. The iOS build needs a Mac with Xcode and was not executed.

## Going live on your domain

`docs/GO_LIVE.md` is the step-by-step path to `https://www.athenop.<tld>` (website) and
`https://demo.athenop.<tld>` (app) with the containers and Caddy in `infra/`: DNS records, the values for `.env`,
the start command and a checklist to tick before calling it live. The production settings pass Django's
`check --deploy` without warnings; a test keeps it that way.

## Production notes

- `DJANGO_SETTINGS_MODULE=config.settings.production` requires `SECRET_KEY` and explicit `ALLOWED_HOSTS`, and enables HSTS, secure cookies and the SSL redirect behind a proxy.
- Demo and pilot environments must never share a database, storage bucket, domain or secrets.
- Before any real patient data: GDPR roles and lawful basis, DPIA, professional secrecy, patient matching, an independent security review, and a pilot contract. See `docs/decisions/` and the blueprint, section 15.
