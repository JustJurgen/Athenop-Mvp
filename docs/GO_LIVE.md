# Going live on your domain (public demo)

This is the shortest safe path from the project folder to `https://www.athenop.<tld>` (website) and
`https://demo.athenop.<tld>` (app), using the files in `infra/`. Everything below has been checked in the
test suite except the steps that need your server (marked **you**).

The public demo shows fictional data only. Nothing on the site may say that the product is cleared for
clinical use, that it offers qualified electronic signatures, or that a compliance review is complete.

## 1. What is already in place

| Topic | Status |
| --- | --- |
| Production settings | `backend/config/settings/production.py`: refuses to start without a strong `SECRET_KEY` and explicit `ALLOWED_HOSTS`; HSTS (1 year, preload), secure cookies, SSL redirect behind a proxy. `manage.py check --deploy` reports no issues (a test runs it on every build). |
| HTTPS | `infra/Caddyfile`: Caddy obtains and renews Let's Encrypt certificates automatically. |
| Headers | Strict Content-Security-Policy (same-origin only, no CDN, no trackers), `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, `nosniff` on every response. |
| Public forms | Contact form: honeypot, validation, rate limit. Sign-in: throttled per account and per address. QR-photo decoding: signed-in clinic staff only, rate limited, 5 MB cap, nothing stored. |
| Records | Other people's records answer 404, never 403. Audit trail is append-only at the database level and hash-chained. |
| Documents | Signed (Ed25519) when stored; checksum and signature verified before every disclosure. |
| Containers | `infra/compose.yaml` (PostgreSQL, object storage, web, app) and `infra/compose.demo.yaml` (adds Caddy on 80/443). |
| Dependencies | Pinned in `requirements.txt`; `flet` is an optional extra of the app so it is not pulled into mobile builds. |

## 2. Server

**You:** one Linux server (2 GB RAM is enough for the demo), Docker or Podman, and two DNS records:

| Record | Purpose |
| --- | --- |
| `www.athenop.<tld>` → server IP | the website (`/`, `/nl/`, `/fr/`, `/es/`) |
| `demo.athenop.<tld>` → server IP | the app (`/app/`) |

## 3. Values

Copy `.env.example` to `.env` on the server and set at least:

```bash
DJANGO_SETTINGS_MODULE=config.settings.production
DEBUG=0
ALLOWED_HOSTS=www.athenop.<tld>,demo.athenop.<tld>
SECRET_KEY=<run: python3 -c "import secrets; print(secrets.token_urlsafe(64))">
DEMO_MODE=1
DEMO_PASSWORD=<a long random password for the three demo accounts>
PRIVATE_STORAGE_ROOT=/var/lib/athenop/private   # documents and signing keys: mount a volume here
FLET_APP_URL=https://demo.athenop.<tld>/app/
ATHENOP_API_URL=http://web:8000                  # inside the compose network; never public
DB_PASSWORD=<random>   STORAGE_ACCESS_KEY=<random>   STORAGE_SECRET_KEY=<random>
```

Edit the two host names at the top of `infra/Caddyfile`.

## 4. Start

```bash
podman compose -f infra/compose.yaml -f infra/compose.demo.yaml up -d --build
# or: docker compose -f infra/compose.yaml -f infra/compose.demo.yaml up -d --build
```

Then check from outside:

```bash
curl -sI https://www.athenop.<tld>/ | grep -i "strict-transport\|content-security"   # both present
curl -sI https://www.athenop.<tld>/api/health/                                       # 404: the API is not public on the website host
```

Open `https://demo.athenop.<tld>/app/?lang=nl` and run the five-minute demo once.

## 5. Before you call it live

- [ ] `https://` works on both host names and `http://` redirects to it.
- [ ] The browser shows no mixed-content or CSP warnings (developer tools, console).
- [ ] The app's demo flow works end to end: request, approve, show code, verify (signature: valid), revoke, refused.
- [ ] Clinic events shows *Audit chain intact*; *Export chain* downloads a JSON file.
- [ ] Backups: a nightly copy of the PostgreSQL volume and of the `PRIVATE_STORAGE_ROOT` volume, restored once on a spare machine.
- [ ] `.env` is not in version control; the values are in a password manager.
- [ ] The website says nowhere that the product is cleared for clinical use, offers qualified electronic signatures, or has a completed compliance review.

## 6. After the demo: the gates before real data

The compliance pack (Security page, *Compliance pack* EN/NL, generated from the code) lists them in detail:
independent security review, review by counsel and the data protection officer (roles, processor agreement,
DPIA), hosting decision, backup and restore rehearsal, incident and erasure procedures, identity assurance.

## Keeping the site up to date

- Team photo: `.venv/bin/python scripts/add_team_photo.py` (or drop the picture into `frontend/assets/team/`); rebuild the web container.
- Texts: `backend/apps/website/translations/*.py`; rebuild the web container.
- Compliance pack: `.venv/bin/python scripts/make_compliance_pack.py`; rebuild.
