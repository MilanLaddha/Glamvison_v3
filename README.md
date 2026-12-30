# GlamVision AI

Virtual clothing try-on, an independent makeup studio, and an outfit stylist that works with the clothes you own.
One login page for users and admins; the admin console shows only aggregate numbers and can never see photos.

**Read these two files too:** `PROJECT_STATUS.md` (what is verified and what is not) and `docs/THIRD_PARTY.md`
(no external APIs are used; one optional model is non-commercial).

---

## 1. How the pieces fit together

```
 Browser ──HTTPS──▶  Caddy (production only)  ──▶  Next.js frontend  (port 3000)
                                                      │  serves pages; forwards /api/v1/* to the backend
                                                      ▼
                                              FastAPI backend (port 8000)  ← only the frontend talks to it
                                               │            │            │
                                               ▼            ▼            ▼
                                        PostgreSQL/    encrypted image   (optional) GPU service
                                        SQLite         files on disk      running IDM-VTON
```

- The browser only ever talks to **one address** (the frontend). The backend's address is never sent to the browser.
- Login creates an **HttpOnly cookie**. Page scripts cannot read it. There is no token in localStorage.
- Images are stored as **encrypted files on the backend's disk**, never in the database.
- The default try-on engine and the makeup engine run **on the CPU, inside the backend**. No GPU or external service is needed.

| Folder | What it is |
|---|---|
| `backend/app` | API (auth, wardrobe, jobs, outfits, admin), database models, security, storage |
| `backend/ai` | makeup engine, recommender, try-on engines (`vton/lite.py` built-in, `vton/service/` GPU wrapper) |
| `frontend/app`, `components`, `lib` | pages and UI; `proxy.ts` is the server-side login gate; `next.config.mjs` holds the proxy and security headers |
| `security/`, `perf/` | attack scripts (pentest, real-browser tests) and the benchmark |
| `docs/` | `DATA_AND_SECURITY.md`, `PERFORMANCE.md`, `THIRD_PARTY.md`, `VTON_SERVICE.md` |
| `docker-compose.yml`, `infrastructure/` | production stack (Caddy + frontend + backend + PostgreSQL) |

---

## 2. What you need installed

Tested versions (Linux): **Python 3.12**, **Node.js 22**, **PostgreSQL 16** (optional), Git.
Windows and macOS were **not tested**; on Windows use WSL2 (Ubuntu) for the least trouble. Other Python versions may not
have a MediaPipe build: this project pins `mediapipe==0.10.21`, which worked on 3.12.

Disk: a few GB (Python packages + Node modules). RAM: I did not measure it; start with 4 GB and watch.

---

## 3. Quick start on your computer (SQLite, about 10 minutes)

Open **two terminals**. SQLite needs no database setup.

**Terminal 1: backend**
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate              # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp ../.env.example .env                # defaults are fine for local testing
ADMIN_PASSWORD='choose-a-strong-pass-12+' python -m app.cli create-admin you@example.com
uvicorn app.main:app --port 8000
```
Wait until it prints `Application startup complete` (the first start takes a few seconds). Check: http://localhost:8000/health shows `{"status":"ok"}`.
API documentation (development only): http://localhost:8000/docs

**Terminal 2: frontend**
```bash
cd frontend
npm install
npm run dev                            # http://localhost:3000
```

**Use it:** open **http://localhost:3000** (use exactly this address, not 127.0.0.1; see Troubleshooting).
- Click *Create an account* to make a normal user, or sign in with the admin email above: you are sent to `/admin` automatically.
- For the faster, production-like build use `npm run build && npm run start` instead of `npm run dev`.

Where your local data goes: `backend/data/app.db` (database) and `backend/data/private_storage/` (encrypted images).
Delete the `backend/data` folder to start from scratch.

---

## 4. Using PostgreSQL instead of SQLite

You only create an **empty database and a user**. The app creates all tables itself on first start.

```sql
-- in psql, as the postgres superuser
CREATE USER glam WITH PASSWORD 'choose-a-strong-password';
CREATE DATABASE glamvision OWNER glam;
```
Then in `backend/.env`:
```
DATABASE_URL=postgresql+psycopg2://glam:choose-a-strong-password@localhost:5432/glamvision
```
Re-run `create-admin` and start the backend as before. (All 46 backend tests also pass on PostgreSQL 16.2.)

Notes:
- There are **no migrations yet** (Alembic is not set up). New columns added in later versions are not applied to an existing database.
  If you upgrade from an earlier copy of this project, run once: `ALTER TABLE users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 0;`
  For a throwaway database, just drop and recreate it.
- Back up with `pg_dump glamvision > backup.sql` **and** back up the images folder and your `ENCRYPTION_KEYS`
  (images cannot be decrypted without the keys).

---

## 5. Configuration reference (backend environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `ENV` | `development` | `production` turns on Secure cookies, HSTS, hides `/docs`, and **refuses to start without strong keys** |
| `SECRET_KEY` | dev placeholder | signs login cookies and image links (32+ chars in production) |
| `ENCRYPTION_KEYS` | derived (dev only) | Fernet key(s) encrypting images; first encrypts, all decrypt (rotation). **Required in production** |
| `DATABASE_URL` | SQLite file | database connection string |
| `STORAGE_DIR` | `./data/private_storage` | where encrypted images live |
| `FRONTEND_URL` | `http://localhost:3000` | the exact public address of the site; the cross-site request guard compares against it |
| `FORWARDED_ALLOW_IPS` | `127.0.0.1` | proxies whose `X-Forwarded-For` header uvicorn may trust |
| `REGISTER_LIMIT`, `JOBS_PER_HOUR` | 10 / 30 | per-IP sign-ups per hour, per-user generation jobs per hour |
| `MAX_UPLOAD_MB` | 10 | per-image upload limit |
| `VTON_ENGINE` | `auto` | `auto` = GPU service if `VTON_SERVICE_URL` is set, else built-in; or force `lite` / `idm` |
| `VTON_SERVICE_URL`, `VTON_SERVICE_TOKEN` | empty | your GPU try-on service (section 8) |

Frontend: the only setting is `BACKEND_INTERNAL_URL` (default `http://localhost:8000`). It is read by the Next.js **server**,
is **baked in when you run `npm run build`**, and is never sent to browsers. Set it before building.

Generate production secrets: `cd backend && python -m app.cli gen-keys` (prints `SECRET_KEY` and `ENCRYPTION_KEYS`).
**Never commit a real `.env`.** It is already in `.gitignore`.

---

## 6. Run the tests and security checks

Run from the project folder, with the backend virtual environment active.

| What | Command | Needs servers? | Last result |
|---|---|---|---|
| Backend unit + integration + security regression | `cd backend && python -m pytest -q` | no | **46 passed**, 95% code coverage (`--cov=app --cov=ai`) |
| Same on PostgreSQL | `TEST_DATABASE_URL='postgresql+psycopg2://glam:pw@localhost/glam_test' python -m pytest -q` | a test database | passed on PG 16.2 |
| Black-box attack script (47 checks) | start backend with `REGISTER_LIMIT=5000`, then `python security/pentest.py http://localhost:8000 backend/data` | backend | **47/47** |
| Real-browser end-to-end + attacks (35 checks) | start backend + `npm run start`, then see `security/browser_e2e.mjs` header | both | **35/35** |
| API fuzzing (schemathesis) | `schemathesis run http://localhost:8000/openapi.json -H "Authorization: Bearer <token>" --checks not_a_server_error --exclude-path /api/v1/auth/logout` | backend (dev mode) | 1,884 hostile requests, 0 server errors |
| SQL injection scan | `sqlmap -u "http://localhost:8000/api/v1/wardrobe?category=upper" --headers="Authorization: Bearer <token>" --batch --level 3` | backend | nothing injectable |
| Code / dependency / secret scans | `bandit -r backend/app backend/ai`, `pip-audit -r backend/requirements.txt`, `cd frontend && npm audit --omit=dev`, `detect-secrets scan --all-files` | no | 0 code findings, 0 npm vulns, 1 known Python advisory, no real secrets |
| Benchmark | `python perf/bench.py http://localhost:8000` | backend | see `docs/PERFORMANCE.md` |

The browser test needs a headless Chrome. I used `npm i puppeteer-core @sparticuz/chromium` in a scratch folder.
These are scripted attacks I wrote against local copies. They are **not** a professional penetration test.

---

## 7. First-run walkthrough (checking everything works)

1. **Wardrobe:** upload a top and a bottom (flat-lay photos on a plain background work best). Colours are detected automatically; edit if wrong.
2. **Makeup Studio:** upload a clear, front-facing face photo, tick *Lips*, pick a shade. A live preview appears; *Save to My Creations* renders full resolution.
3. **Virtual Try-On:** upload your photo (head and shoulders visible) and a flat-lay garment photo. You get the built-in *quick preview* (a 2D overlay).
4. **Outfit Stylist:** pick an occasion, *Style me*, like/dislike, save outfits. They appear in **My Creations**.
5. **Settings:** training consent is **off** by default. Deleting your account needs your password and removes all images.
6. **Admin:** sign in with the admin account: totals, traffic, block/unblock (with confirmation). No images anywhere.

---

## 8. Try-on engines

- **Built-in "lite" (default):** CPU only, my own 2D fitting code. It overlays the garment on your photo, matched to your shoulders and lighting.
  It cannot remove the top you are wearing and is not photorealistic. It is clearly labelled as a preview in the app.
- **IDM-VTON (optional, photorealistic):** needs an NVIDIA GPU machine. Follow `docs/VTON_SERVICE.md`, then set `VTON_SERVICE_URL`/`VTON_SERVICE_TOKEN`.
  **Its license is non-commercial (CC BY-NC-SA 4.0).** The real model has never been run in this project's test environment.

---

## 9. Putting it on the internet

You need: a **domain name** (about a year's registration; any registrar), and a **server** (VPS). I have not tested any specific
provider and do not quote prices; compare current offers yourself. Anything with Docker and a public IPv4 address works.

### Option A (recommended): one VPS with Docker Compose
This runs Caddy (automatic free HTTPS), the frontend, the backend and PostgreSQL on one machine. The compose file was **not run**
in my environment (no Docker there), so expect to fix small things on first run.

1. **Server:** a Linux VPS (Ubuntu 22.04/24.04 LTS). Suggested starting point: 2 vCPU / 4 GB RAM / 40 GB disk. This is a guess; I did not measure memory use. Add a swap file if builds run out of memory.
2. **DNS:** at your registrar create an **A record** `glam.example.com` → the server's IP. Wait until `ping glam.example.com` resolves.
3. **Install Docker** (follow docs.docker.com for your OS), then `git clone` or upload this project to the server.
4. **Firewall:** allow only SSH, 80 and 443 (`ufw allow OpenSSH && ufw allow 80 && ufw allow 443 && ufw enable`). Do **not** open 5432, 8000 or 3000.
5. **Configure:** `cp infrastructure/compose.env.example .env`, then set `DOMAIN`, `FRONTEND_URL` (`https://glam.example.com`), a long `POSTGRES_PASSWORD`.
   Generate the two keys: `docker compose run --rm backend python -m app.cli gen-keys` and paste them in. **Store `.env` and a copy of `ENCRYPTION_KEYS` in a password manager.**
6. **Start:** `docker compose up -d --build` (the first build takes several minutes). Check `docker compose ps` and `docker compose logs -f backend`.
7. **Create the admin:** `docker compose exec backend sh -c "ADMIN_PASSWORD='your-strong-password' python -m app.cli create-admin you@example.com"`
8. **Open** `https://glam.example.com`, register a test user, and walk through section 7. Caddy gets the HTTPS certificate on first request (ports 80/443 must be reachable).
9. **Backups (do this on day one):**
   `docker compose exec db pg_dump -U glam glamvision > backup-$(date +%F).sql`, plus copy the `storage` volume (images) and keep `ENCRYPTION_KEYS`. Test a restore once.
10. **Update later:** `git pull && docker compose up -d --build`. Remember there are no migrations: schema changes need manual SQL.

### Option B: without Docker (systemd)
Install PostgreSQL, Python 3.12 and Node 22 on the server. Run the backend with `ENV=production` and the keys as environment variables
(`uvicorn app.main:app --host 127.0.0.1 --port 8000 --proxy-headers`), build the frontend with `BACKEND_INTERNAL_URL=http://127.0.0.1:8000 npm run build`
and run `npm run start`, each as a systemd service. Put Caddy or nginx in front for HTTPS and proxy everything to port 3000.

### Option C: splitting services
- **Managed PostgreSQL:** fine; set `DATABASE_URL`. Enable its encryption and automatic backups.
- **Frontend on Vercel/Netlify-style hosts:** possible in principle (point `BACKEND_INTERNAL_URL` at your public HTTPS backend), but I have **not tested it**, and
  serverless platforms commonly cap request sizes (a few MB), which can break 10 MB photo uploads. Test uploads before choosing this.
  The backend would then be publicly reachable, so keep the cross-site guard (`FRONTEND_URL`) exact.
- **GPU try-on:** rent a GPU machine only when you need photorealistic results, and keep it firewalled to your backend's IP (`docs/VTON_SERVICE.md`).

### Before real users upload photos (checklist)
- [ ] HTTPS works and `http://` redirects (Caddy does this); cookies are `Secure`.
- [ ] `ENV=production`, strong `SECRET_KEY`, `ENCRYPTION_KEYS` set and backed up. The app refuses to start otherwise.
- [ ] Only ports 22/80/443 open; database and backend not reachable from outside.
- [ ] Admin password is strong and unique; admin account used only for admin work.
- [ ] Backups run automatically and a restore has been tested.
- [ ] Privacy policy and consent text written (face photos are personal data; laws such as India's DPDP Act or the GDPR may apply). Ask a lawyer.
- [ ] You decided whether the use is commercial (affects IDM-VTON, see `docs/THIRD_PARTY.md`).
- [ ] Redis-backed rate limiting if you run more than one backend process (the built-in limiter is per process).
- [ ] A professional security review of the deployed system.

---

## 10. Troubleshooting (problems I actually hit)

| Symptom | Cause and fix |
|---|---|
| `pip install` fails on `mediapipe` | Unsupported Python version. Use 3.12 (`mediapipe==0.10.21` is pinned) |
| Browser shows "Cross-site request blocked" (403) | `FRONTEND_URL` does not exactly match the address in your browser. Use `http://localhost:3000` in both, or update `FRONTEND_URL` and restart the backend |
| You log in but are sent back to the login page | You set `ENV=production` on plain `http://`: production cookies are HTTPS-only. Use `ENV=development` locally, or serve HTTPS |
| Frontend shows errors / "Connection refused" right after start | The backend is still starting (first start is slow). Wait for `/health` to answer |
| Changed `BACKEND_INTERNAL_URL` but nothing changed | It is baked in at build time: stop, run `npm run build` again |
| Photo upload fails with 413 | Over 10 MB per image (or over 25 MB per request). Lower resolution, or raise `MAX_UPLOAD_MB` and the `proxyClientMaxBodySize` in `frontend/next.config.mjs` together |
| "No face detected" | Use a larger, front-facing, well-lit face. Group photos with small faces are rejected on purpose |
| Try-on says "Could not isolate the garment" | Use a flat-lay garment photo on a plain, evenly lit background |
| Try-on says "No person detected" | Show head and both shoulders, facing the camera |
| 429 "Too many requests" | Built-in rate limits (sign-ups, logins, jobs). Wait, or raise the limits for testing |
| App won't start in production: `RuntimeError: Set ...` | Missing/weak `SECRET_KEY` or missing `ENCRYPTION_KEYS`; generate with `python -m app.cli gen-keys` |
| Images unreadable after moving servers | `ENCRYPTION_KEYS` changed or lost. Restore the original keys (they cannot be recovered) |
| `column users.token_version does not exist` | Database created by an older version; run the `ALTER TABLE` in section 4 |

---

## 11. Known limitations (honest list)

Not implemented: password reset, email verification, two-factor login, database migrations (Alembic), a re-encryption tool for key rotation,
a real job queue (jobs run inside the backend process), Redis rate limiting, and the model-training pipeline (the consent flag is stored; nothing trains on photos).
Not verified: the real IDM-VTON model, the Docker Compose stack, Windows/macOS, and any hosting provider.
Details and the full security assessment: `docs/DATA_AND_SECURITY.md`.
