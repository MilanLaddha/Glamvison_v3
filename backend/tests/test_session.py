"""Cookie-session behaviour: HttpOnly, CSRF/origin guard, real logout, revocation."""
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.config import settings
from conftest import make_user


def fresh():
    return TestClient(app, base_url="http://testserver")


def login_cookie(email, pw="correct-horse-battery"):
    c = fresh(); r = c.post("/api/v1/auth/login", json={"email": email, "password": pw}, headers={"Origin": settings.frontend_url})
    return c, r


def test_cookie_flags_and_no_token_in_body(client):
    _, u = make_user(client)
    c, r = login_cookie(u["email"])
    sc = r.headers["set-cookie"].lower()
    assert r.status_code == 200 and "token" not in r.text
    assert "httponly" in sc and "samesite=lax" in sc and "path=/" in sc and "max-age=" in sc
    assert "secure" not in sc  # dev over http
    settings.env = "production"
    try:
        r2 = fresh().post("/api/v1/auth/login", json={"email": u["email"], "password": "correct-horse-battery"}, headers={"Origin": settings.frontend_url})
    finally:
        settings.env = "development"
    assert "secure" in r2.headers["set-cookie"].lower()


def test_cookie_authenticates_and_csrf_guard_blocks_cross_site(client):
    _, u = make_user(client)
    c, _ = login_cookie(u["email"])
    assert c.get("/api/v1/users/me").json()["email"] == u["email"]
    body = {"display_name": "x"}
    assert c.patch("/api/v1/users/me", json=body, headers={"Origin": "https://evil.example"}).status_code == 403
    assert c.patch("/api/v1/users/me", json=body, headers={"Origin": "null"}).status_code == 403
    assert c.patch("/api/v1/users/me", json=body).status_code == 403                       # cookie but no Origin
    assert c.patch("/api/v1/users/me", json=body, headers={"Origin": settings.frontend_url}).status_code == 200
    assert fresh().post("/api/v1/auth/login", json={"email": u["email"], "password": "x"}, headers={"Origin": "https://evil.example"}).status_code == 403
    assert c.get("/api/v1/users/me", headers={"Origin": "https://evil.example"}).status_code == 200  # safe methods carry no state change


def test_logout_revokes_every_issued_token(client):
    h, u = make_user(client)
    c, _ = login_cookie(u["email"])
    stolen_cookie = c.cookies.get("gv_session")
    assert c.post("/api/v1/auth/logout", headers={"Origin": settings.frontend_url}).status_code == 204
    assert "gv_session" not in c.cookies or not c.cookies.get("gv_session")
    assert client.get("/api/v1/users/me", headers=h).status_code == 401                       # earlier bearer token dead
    assert client.get("/api/v1/users/me", headers={"Authorization": "Bearer " + stolen_cookie}).status_code == 401
    assert fresh().get("/api/v1/users/me", cookies={"gv_session": stolen_cookie}).status_code == 401
    c2, r = login_cookie(u["email"])                                                            # logging in again works
    assert c2.get("/api/v1/users/me").status_code == 200


def test_bad_cookies_rejected(client):
    for val in ("garbage", "a.b.c", ""):
        assert fresh().get("/api/v1/users/me", cookies={"gv_session": val}).status_code == 401
    _, u = make_user(client)
    c, _ = login_cookie(u["email"])
    tampered = c.cookies.get("gv_session")[:-3] + "AAA"
    assert fresh().get("/api/v1/users/me", cookies={"gv_session": tampered}).status_code == 401


def test_blocked_user_cookie_is_dead(client):
    ha, _ = make_user(client, admin=True)
    _, u = make_user(client)
    c, _ = login_cookie(u["email"])
    assert client.post(f"/api/v1/admin/users/{u['id']}/block", headers=ha).status_code == 200
    assert c.get("/api/v1/users/me").status_code == 403
