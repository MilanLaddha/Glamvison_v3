# GlamVision AI: status (verified vs not)

## Verified in the build sandbox
- Backend: 31 pytest tests pass (SQLite and PostgreSQL 16.2) (`cd backend && python -m pytest -q`): auth + roles, block/unblock, ownership,
  signed/expiring/owner-bound image URLs, admin cannot reach images, upload validation, honest makeup/VTON
  failure paths, recommender, outfits CRUD, consent, account deletion removes files, analytics, makeup engine.
- Live server smoke test: admin CLI, login role, CORS restricted to FRONTEND_URL, user gets 403 on admin APIs,
  files on disk are Fernet-encrypted.
- Frontend: `next build` succeeds (type-check included), 10 pages.

## NOT verified / not done (do not assume these work)
- Makeup: now run on two real portraits (detection OK; blush/contour/eyeshadow tuned after visual inspection; real-face
  regression test added). Only 2 photos checked: try varied skin tones, angles, glasses, lighting. Faces that are
  small or not frontal-ish are rejected with a clear message. Mascara is not implemented.
- IDM-VTON: GPU service written (backend/ai/vton/service) and wired to the official demo's `tryon` endpoint; plumbing verified
  against a stand-in with the same signature. The REAL model has never been run here (no GPU): follow docs/VTON_SERVICE.md
  and expect possible small fixes. Upper-body only. License is CC BY-NC-SA 4.0 (non-commercial).
- Frontend was compiled, not exercised in a browser. No frontend tests written.
- Docker/Compose and PostgreSQL: written, never run. Alembic migrations not set up (tables auto-created at start).
- Not implemented: forgot/reset password, email verification, refresh-token rotation (access token only, 60 min,
  kept in localStorage), image embeddings in recommender (rules + colour + feedback only), training pipeline
  (consent is recorded; no dataset/training code), S3 storage backend (local encrypted disk only), Redis/queue
  (FastAPI BackgroundTasks, in-process), in-memory rate limiter (single process), human parsing/pose steps.
- Deployment guide, maintenance guide, ER diagram: not written.

## Added in the security/testing pass (see docs/DATA_AND_SECURITY.md, docs/PERFORMANCE.md)
- Built-in CPU try-on engine ("lite", 2D fitting, ai/vton/lite.py), default when no GPU service is configured.
  It is NOT generative: it overlays the garment, cannot remove your current top, needs a front-facing photo and a flat-lay garment photo on a plain background.
- Live black-box pentest (security/pentest.py): 40/40 dev, 42/42 production mode, 38/38 on PostgreSQL. 10 weaknesses found and fixed.
- Real PostgreSQL 16.2 test run passes all tests. Next.js 16.5 / React 19, 0 npm vulnerabilities. 1 open Python advisory (protobuf, documented).
- Still not done: browser UI testing, Docker run, Alembic migrations, password reset, email verification, httpOnly-cookie sessions, Redis rate limiting, real IDM-VTON run.

## Update: sessions, browser testing, README (latest)
- Sessions are HttpOnly cookies with a cross-site request guard and real logout/revocation (token_version). Frontend proxies /api/v1 to a private backend; route gate (proxy.ts) sends visitors without a session to /login.
- Verified: pytest 46 (95% coverage; also on PostgreSQL 16.2 and a clean-room install), live pentest 47/47, real headless-Chrome end-to-end + attack suite 35/35, schemathesis 1,884 requests / 0 server errors, sqlmap negative, bandit 0, npm audit 0, secret scan clean.
- Third-party audit: no external APIs; licenses summarised in docs/THIRD_PARTY.md (IDM-VTON optional model is non-commercial).
- Still not verified: Docker Compose/Caddy stack, real IDM-VTON, Windows/macOS, any hosting provider, Vercel-style hosting with large uploads.
