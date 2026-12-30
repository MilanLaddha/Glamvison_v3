# Where your data lives, and how it is protected

## 1. Where each kind of data is stored
| Data | Location | Protection |
|---|---|---|
| Account (email, name, role, consent flag) | Your database: `backend/data/app.db` (SQLite, dev) or your **PostgreSQL** database | Not encrypted by the app. Use an encrypted disk / managed-DB encryption. File mode 0600 (SQLite) |
| Passwords | `users.password_hash` in the database | **Argon2id** hash only. The password itself is never stored or logged |
| Photos, garments, wardrobe images, results | Files in `STORAGE_DIR` (`backend/data/private_storage/<user-id>/<random>.bin`; Docker volume `storage`). **Never in the database, never in a public bucket** | Encrypted with **Fernet (AES-128-CBC + HMAC-SHA256)** using `ENCRYPTION_KEYS`. Files are mode 0600, dirs 0700. EXIF/GPS stripped on upload |
| Image metadata (owner, kind, size, key) | `images` table | Owner-scoped in every query |
| Wardrobe details, outfits, feedback, jobs | Database tables | Owner-scoped in every query |
| Login session | **HttpOnly cookie** `gv_session` (60-min signed token; SameSite=Lax; Secure in production). Not in localStorage, not readable by page scripts. Anonymous analytics id in `sessionStorage` | Server can revoke it (logout / block) |
| Page-view analytics | `page_events` table (path, random session id, user id if logged in) | Admin sees only aggregates |
| Photos sent for IDM-VTON try-on | Transiently to **your** GPU machine (HTTPS + bearer token). Our service deletes its temp files after each request; the official Gradio demo may keep its own cache, so check it | Host it somewhere you trust; disclose it in your privacy policy |
| Third parties | **None.** The only outbound call in the backend is to your own GPU service (verified by code search). No analytics SDKs, no external AI APIs | |

Everything above stays on infrastructure you control. Nothing is sent to Anthropic or any other vendor by the app.

Who can read images: the owner (via 5-minute signed URLs); nobody else through the app, **including admins** (the admin API has no image code; verified by tests and the pentest). Anyone with shell access to the server who also has `ENCRYPTION_KEYS` can decrypt files. Protect the server and the keys accordingly.

## 2. Keys and passwords: inventory
| Secret | Purpose | Where it must live | Notes |
|---|---|---|---|
| `SECRET_KEY` | Signs login tokens and image URLs | Server environment only | Production refuses to start if missing, short, or the dev default |
| `ENCRYPTION_KEYS` | Encrypts images | Server environment only | Comma-separated Fernet keys: first encrypts, all decrypt. **Losing it = images unrecoverable. Back it up separately from the data** |
| `POSTGRES_PASSWORD` / `DATABASE_URL` | Database access | Server environment only | Do not publish port 5432 |
| `VTON_SERVICE_TOKEN` | Backend to GPU service auth | Both servers' environment | |
| Admin password | First admin | Typed at the CLI prompt or `ADMIN_PASSWORD` for one command; **never stored** (only its hash) | |
Generate secrets: `cd backend && python -m app.cli gen-keys`.
Cleanliness check performed on the project: secret scanner (11 flags, all reviewed: placeholders, test fixtures, variable names), regex search for hardcoded credentials (0), no `.env` files in the project, `.env` is in `.gitignore`.
**I cannot see your machine or repository.** Run the same scan before you push: `pip install detect-secrets && detect-secrets scan --all-files`. If you ever pasted a real key into chat, an issue or a commit, rotate it.
Key rotation: add a new key at the front of `ENCRYPTION_KEYS` (old ones stay so old images still decrypt). A re-encryption script is NOT written yet. Rotating `SECRET_KEY` logs everyone out.

## 3. Hardening implemented
Argon2id; JWT with issuer/expiry required and fixed algorithm; per-IP and per-account login throttling; password required to delete an account; strict upload validation (real image decode, JPEG/PNG/WEBP only, size and pixel limits, re-encode); request-body cap; owner checks on every resource; admin role checked server-side from the DB; blocked users rejected on every request; sanitized errors (no stack traces, no echo of input); security headers (CSP, nosniff, frame deny, no-referrer, HSTS in production, no caching of API data); production hides `/docs` and `/openapi.json`; CORS limited to your frontend origin; CPU work off the event loop.

## 4. Testing performed (all executed, results real)
| Test | Result |
|---|---|
| Backend unit + integration + security regression (pytest) | **46 passed**, 95% coverage; also **46 passed on PostgreSQL 16.2** and in a clean-room install |
| Live black-box pentest (`security/pentest.py`, real HTTP) | **47/47** (dev); production mode and PostgreSQL runs passed on earlier versions of the script |
| Real browser (headless Chrome, security flags left ON) end-to-end + attacks (`security/browser_e2e.mjs`) | **35/35**: full user journey, admin console, XSS payloads, cross-origin read/CSRF, clickjacking, HttpOnly cookie, logout, bundle contents |
| API fuzzing, schemathesis | 1,884 generated hostile requests over 35 endpoints: 0 server errors |
| sqlmap (level 3, risk 2) on login body and an authenticated query parameter | nothing injectable |
| Static analysis (bandit) | 0 findings |
| Dependency audit | npm: 0 vulnerabilities. Python: 1 open advisory (protobuf), see below |
| Secret scan + manual review | No real secrets; no `.env` in the project |
| Performance (`perf/bench.py`) | `docs/PERFORMANCE.md` |

Attacks run: unauthenticated access to every endpoint; cross-user access (IDOR) on every resource; forged / alg=none / wrong-key / expired tokens; role escalation via request fields; admin endpoints as a normal user; SQL injection; path traversal; decompression bombs; script/PHP/SVG/GIF/polyglot uploads; EXIF leakage; oversized bodies; brute force; user enumeration and timing; fuzzing of every write endpoint; simultaneous duplicate registration; cross-site request forgery with and without cookies; cookie theft from page scripts; clickjacking; stored XSS payloads in names; session reuse after logout; files and database inspected at rest.

## What a visitor can see in Chrome's inspector
Nothing sent to a browser can be hidden, so the rule is: **send nothing worth stealing, and enforce everything on the server.**
- **Hidden / absent:** no secrets, keys, passwords or `.env` values (scanned the whole built site: none); **no source maps** (the original TypeScript is not downloadable; a direct request returns 404); the **backend address** (the browser only talks to your own domain; the backend URL exists only on the Next.js server); the session cookie (HttpOnly, invisible to scripts and to the console).
- **Visible (unavoidable):** the minified JavaScript, the page HTML, and the API paths such as `/api/v1/wardrobe` in the Network tab. This is true of every website. Visibility of a path gives an attacker nothing without a valid session, because every endpoint checks login, ownership and role on the server (tested above).
- **Without a session, a visitor only receives the login page.** App and admin pages redirect to `/login` before any of their content is sent. Their JavaScript chunks are not linked from the login page, but a determined person who guesses chunk names could fetch the admin UI code. It contains no secrets and no data. If that bothers you, host the admin UI as a separate app on a private address (VPN/IP allow-list).
- **Minified is not secret.** I did not add JavaScript "obfuscation": it gives no real protection, slows the site and can break it.

### Vulnerabilities this found, all fixed
1. A lone invalid Unicode character in a JSON body crashed the validation-error handler (dropped connection, input reflected). Replaced with a sanitized handler.
2. Simultaneous registration with one email returned HTTP 500 for some requests. Now 409.
3. Encrypted image files were world-readable by default. Now mode 0600.
4. A bad `intensity`/shade value in makeup requests caused a server error. Strict validation (422).
5. `/openapi.json` was public in production. Disabled.
6. Heavy image work blocked the whole server (health check took 819 ms during renders). Moved to threads (4.7 ms).
7. The recommender took 1.8 s at 120 wardrobe items (combinatorial CPU abuse). Pruned (19 ms).
8. `mediapipe==0.10.14` no longer installed on fresh environments; pinned to 0.10.21.
9. Next.js/PostCSS advisories; upgraded to Next 16.5 (0 npm vulnerabilities).
10. Encryption key was derived from the login secret; now separate, required in production, rotatable.
11. Login tokens lived in `localStorage` (stealable by any injected script) and could not be revoked. Sessions are now HttpOnly cookies, with a cross-site request guard and real server-side logout.
12. The frontend shipped the backend URL and the browser called the API directly. The browser now only talks to the frontend (proxy), and the backend can be completely private.
13. A fuzzing/pentest artefact: my own test tools revoked their own sessions by hitting logout; fixed in the scripts (not an app bug, noted so the results are read correctly).

## 5. Known risks you should accept or fix (honest list)
- **protobuf 4.25.9 advisory (PYSEC-2026-1805):** open. MediaPipe requires protobuf < 5 and protobuf 5 breaks it (tested). I could not read the advisory text; my assessment is that it is not reachable because the app never parses untrusted protobuf data. Re-check when MediaPipe updates.
- **CSP allows inline scripts** (`'unsafe-inline'`) because Next.js needs them without a nonce setup. This weakens XSS defence in depth. The session cookie being HttpOnly limits the damage; React escapes all output and no unsafe HTML patterns exist (checked).
- **Sessions last 60 minutes with no refresh;** logout and blocking revoke immediately. Changing a password does not exist yet (no reset flow).
- **Signed image URLs carry a token in the query string** (5 min, owner-bound). They can appear in server logs and browser history.
- **Rate limiting is in-memory, per process, keyed by client IP.** Behind a proxy the client IP comes from `X-Forwarded-For`; `FORWARDED_ALLOW_IPS` must list only your own proxy network (the compose file does; Docker not run here). Per-account login lockout works regardless. Use Redis when you run several backend processes.
- **TLS is not handled by the app.** Caddy/nginx must provide HTTPS; production cookies will not work without it.
- **Not implemented:** password reset, email verification, MFA, database migrations, key re-encryption tool, database-level encryption, automatic backups. The training-consent flag is stored but no training pipeline exists.
- Registration reveals whether an email exists (409), a common trade-off.
- **Scope of testing:** scripted and automated attacks against local instances (including a real browser). Not a professional penetration test; it cannot see your hosting, network, OS, DNS, or people. Get the deployed system reviewed before accepting real users' photos.
- Docker Compose and Caddy files are written but were not run. The real IDM-VTON model was not run.
