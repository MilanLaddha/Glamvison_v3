# Performance (measured with `perf/bench.py` on a 1-vCPU sandbox; your hardware will differ)
| Operation | p50 | p95 |
|---|---|---|
| Makeup live preview (5 categories, 512 px) | 114 ms | 124 ms |
| Makeup full-resolution job (2048 px, queued, saved) | 2.6 s | 2.8 s |
| Built-in try-on job (512 px person, queued, saved) | 0.52 s | 0.53 s |
| Wardrobe upload (validate, colour detect, encrypt, store) | 11 ms | 16 ms |
| Recommendations, 30 items / 120 items (uncached) | 12 ms / 19 ms | 21 ms / 20 ms |
| Recommendations (cached) | 5 ms | 6 ms |
| `GET /users/me`, 20 concurrent users | 40 ms | 52 ms (449 req/s) |
| `GET /wardrobe` (120 items), 20 concurrent users | 167 ms | 248 ms (107 req/s) |
| `/health` while 6 users render previews | 4.7 ms | 20 ms |
| Argon2id verify (login) | 168 ms | 173 ms (intentional cost) |
Before optimisation: `/health` during renders was 819 ms (server frozen), recommendations at 120 items 1.76 s.
IDM-VTON (GPU) performance was NOT measured; no GPU was available.
Scaling notes: one CPU core handles roughly 8 makeup previews per second; add uvicorn workers (one per core) and move jobs to a real queue (Redis/RQ or Celery) before heavy traffic.
