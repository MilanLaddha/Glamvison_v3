"""Security regression tests: every attack below was actively tried against the running API."""
import base64, datetime as dt, io, json, os, subprocess, sys
import jwt, pytest
from PIL import Image
from conftest import jpg, make_user, add_item
from app.config import settings
from app import security


def b64(d): return base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()


def test_security_headers_present(client):
    h = client.get("/health").headers
    assert h["x-content-type-options"] == "nosniff" and h["x-frame-options"] == "DENY"
    assert h["referrer-policy"] == "no-referrer" and "frame-ancestors 'none'" in h["content-security-policy"]
    assert h["cache-control"] == "no-store"


def test_forged_and_invalid_jwts_are_rejected(client):
    _, u = make_user(client)
    now = dt.datetime.now(dt.timezone.utc)
    good = {"sub": u["id"], "exp": now + dt.timedelta(minutes=5), "iss": "glamvision"}
    forged = {
        "alg_none": b64({"alg": "none", "typ": "JWT"}) + "." + b64({"sub": u["id"], "exp": 9999999999, "iss": "glamvision"}) + ".",
        "wrong_key": jwt.encode(good, "attacker-key-attacker-key-attacker-key", algorithm="HS256"),
        "expired": jwt.encode({**good, "exp": now - dt.timedelta(minutes=1)}, settings.secret_key, algorithm="HS256"),
        "no_issuer": jwt.encode({"sub": u["id"], "exp": now + dt.timedelta(minutes=5)}, settings.secret_key, algorithm="HS256"),
        "garbage": "not.a.jwt",
    }
    for name, t in forged.items():
        assert client.get("/api/v1/users/me", headers={"Authorization": "Bearer " + t}).status_code == 401, name
    assert client.get("/api/v1/users/me", headers={"Authorization": "Bearer " + jwt.encode(good, settings.secret_key, algorithm="HS256")}).status_code == 200


def test_cannot_self_assign_admin(client):
    r = client.post("/api/v1/auth/register", json={"email": "evil@example.com", "password": "a-long-password-1", "role": "ADMIN", "is_blocked": False})
    assert r.status_code == 201 and r.json()["user"]["role"] == "USER"
    tok = {"Authorization": "Bearer " + r.cookies.get("gv_session")}
    client.cookies.clear()
    assert client.get("/api/v1/admin/overview", headers=tok).status_code == 403
    assert client.patch("/api/v1/users/me", headers=tok, json={"display_name": "x", "role": "ADMIN"}).json()["role"] == "USER"












def test_per_account_login_lockout(client):
    _, u = make_user(client)
    codes = []
    for _i in range(10):
        security._hits.pop("login:testclient", None)  # isolate from the per-IP limiter
        codes.append(client.post("/api/v1/auth/login", json={"email": u["email"], "password": "wrong-password-x"}).status_code)
    assert 429 in codes and codes[0] == 401
    security._hits.clear()


def test_production_refuses_weak_or_missing_secrets():
    base = {**os.environ, "ENV": "production", "PYTHONPATH": "."}
    for env in ({"SECRET_KEY": "dev-only-change-me-dev-only-change-me"}, {"SECRET_KEY": "short"},
                {"SECRET_KEY": "x" * 40}):  # last: strong secret but no ENCRYPTION_KEYS
        r = subprocess.run([sys.executable, "-c", "import app.config"], env={**base, **env}, capture_output=True, text=True)
        assert r.returncode != 0 and "RuntimeError" in r.stderr, env


def test_error_responses_do_not_leak_internals(client):
    h, _ = make_user(client)
    r = client.post("/api/v1/makeup/jobs", headers=h, files={"file": ("a.jpg", jpg(), "image/jpeg")}, data={"selections": '{"lips": {"intensity": "NaN-bomb"}}'})
    assert r.status_code == 422 and "Traceback" not in r.text and "sqlalchemy" not in r.text.lower() and "/home/" not in r.text
    bad = ['{"lips": {"intensity": NaN}}', '{"lips": {"shade": "#zzzzzz"}}', '{"lips": {"shade": {"a": 1}}}', '{"lips": "red"}',
           '{"lips": {"type": "acid"}}', '[1,2]', '{"blush": {"intensity": [1]}}', "not json"]
    for sel in bad:
        r = client.post("/api/v1/makeup/preview", headers=h, files={"file": ("a.jpg", jpg(), "image/jpeg")}, data={"selections": sel})
        assert r.status_code == 422, sel




def test_concurrent_duplicate_registration_never_500(client):
    import concurrent.futures as cf
    security._hits.clear(); settings.register_limit = 1000
    body = {"email": "race@example.com", "password": "a-long-password-1"}
    with cf.ThreadPoolExecutor(10) as ex:
        codes = list(ex.map(lambda _: client.post("/api/v1/auth/register", json=body).status_code, range(10)))
    settings.register_limit = 10
    assert codes.count(201) == 1 and all(c in (201, 409) for c in codes), codes


def test_stored_files_are_owner_only(client):
    import stat
    h, u = make_user(client)
    add_item(client, h)
    from app.db import SessionLocal
    from app.models import Image
    with SessionLocal() as db:
        key = db.query(Image).filter(Image.user_id == u["id"]).first().key
    mode = stat.S_IMODE(os.stat(os.path.join(settings.storage_dir, key)).st_mode)
    assert mode == 0o600, oct(mode)
