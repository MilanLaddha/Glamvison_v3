import logging
import os
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import event
from .config import settings
from .db import Base, engine
from . import models  # noqa: F401
from .routers import auth, gallery, jobs, admin

if engine.dialect.name == "sqlite":
    @event.listens_for(engine, "connect")
    def _fk(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")

Base.metadata.create_all(engine)  # dev convenience; production uses Alembic (see docs)
if engine.dialect.name == "sqlite" and engine.url.database and os.path.exists(engine.url.database):
    os.chmod(engine.url.database, 0o600)  # database file readable by the owner only

_prod = settings.env == "production"
app = FastAPI(title="GlamVision AI", version="0.1.0", docs_url=None if _prod else "/docs",
              redoc_url=None, openapi_url=None if _prod else "/openapi.json")
app.add_middleware(CORSMiddleware, allow_origins=[settings.frontend_url], allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])
for r in (auth, gallery, jobs, admin):
    app.include_router(r.router)


@app.get("/health")
def health():
    return {"status": "ok"}


log = logging.getLogger("glamvision")
MAX_BODY = (settings.max_upload_mb * 2 + 5) * 1024 * 1024  # two images + form fields


@app.middleware("http")
async def security_layer(request: Request, call_next):
    cl = request.headers.get("content-length")
    if cl and cl.isdigit() and int(cl) > MAX_BODY:
        return JSONResponse({"detail": "Request too large"}, status_code=413)
    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        # CSRF / cross-site protection. Browsers always send Origin on these methods. Non-browser clients send none.
        origin = request.headers.get("origin")
        has_cookie = "gv_session" in request.cookies and "authorization" not in request.headers
        if (origin and origin.rstrip("/") != settings.frontend_url.rstrip("/")) or (has_cookie and not origin):
            return JSONResponse({"detail": "Cross-site request blocked"}, status_code=403)
    resp = await call_next(request)
    h = resp.headers
    h["X-Content-Type-Options"] = "nosniff"
    h["X-Frame-Options"] = "DENY"
    h["Referrer-Policy"] = "no-referrer"
    h["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    h["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
    h.setdefault("Cache-Control", "no-store")
    if settings.env == "production":
        h["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return resp


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("Unhandled error on %s", request.url.path)  # details stay in server logs, never in the response
    return JSONResponse({"detail": "Internal server error"}, status_code=500)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    """Return only where/why a field failed. The default handler echoes the submitted value, which can crash on
    invalid Unicode (lone surrogates) and reflects attacker-controlled input."""
    return JSONResponse({"detail": [{"loc": [str(x) for x in e["loc"]], "msg": str(e["msg"])[:200]} for e in exc.errors()]}, status_code=422)
