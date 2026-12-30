import base64, hashlib, hmac, time, datetime as dt
import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, InvalidHashError
from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session
from .config import settings
from .db import get_db
from .models import User

ph = PasswordHasher()  # Argon2id by default


def hash_password(p: str) -> str:
    return ph.hash(p)


def verify_password(h: str, p: str) -> bool:
    try:
        return ph.verify(h, p)
    except (VerifyMismatchError, InvalidHashError):
        return False


def make_token(user: User) -> str:
    exp = dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=settings.access_token_minutes)
    return jwt.encode({"sub": user.id, "exp": exp, "iat": dt.datetime.now(dt.timezone.utc), "iss": "glamvision", "tv": user.token_version}, settings.secret_key, algorithm="HS256")


COOKIE = "gv_session"


def set_session(response: Response, user: User):
    """Browser sessions live in an HttpOnly cookie: page scripts (including injected ones) can never read it."""
    response.set_cookie(COOKIE, make_token(user), max_age=settings.access_token_minutes * 60, httponly=True,
                        secure=settings.env == "production", samesite="lax", path="/")


def clear_session(response: Response):
    response.delete_cookie(COOKIE, path="/", httponly=True, secure=settings.env == "production", samesite="lax")


def _user_from_request(request: Request, db: Session) -> User | None:
    auth = request.headers.get("authorization")
    token = auth[7:] if auth and auth.lower().startswith("bearer ") else request.cookies.get(COOKIE)
    if not token:
        return None
    try:
        data = jwt.decode(token, settings.secret_key, algorithms=["HS256"], issuer="glamvision", options={"require": ["exp", "sub", "iss"]})
    except jwt.PyJWTError:
        return None
    user = db.get(User, data["sub"])
    if not user or data.get("tv", 0) != user.token_version:  # logged out / revoked
        return None
    return user


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    user = _user_from_request(request, db)
    if not user:
        raise HTTPException(401, "Not authenticated")
    if user.is_blocked:
        raise HTTPException(403, "Account blocked")
    return user


def optional_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    u = _user_from_request(request, db)
    return u if u and not u.is_blocked else None


def admin_user(user: User = Depends(current_user)) -> User:
    if user.role != "ADMIN":  # role comes from the database, never from the client
        raise HTTPException(403, "Admin only")
    return user


# --- signed, expiring, owner-bound image URLs ---
def _sig(payload: str) -> str:
    return hmac.new(settings.secret_key.encode(), payload.encode(), hashlib.sha256).hexdigest()[:32]


def sign_image(user_id: str, image_id: str) -> str:
    exp = int(time.time()) + settings.signed_url_seconds
    payload = f"{user_id}.{image_id}.{exp}"
    return base64.urlsafe_b64encode(payload.encode()).decode() + "." + _sig(payload)


def verify_image_token(token: str, image_id: str) -> str | None:
    try:
        raw, sig = token.rsplit(".", 1)
        payload = base64.urlsafe_b64decode(raw.encode()).decode()
        uid_, iid, exp = payload.split(".")
    except Exception:
        return None
    if not hmac.compare_digest(sig, _sig(payload)) or iid != image_id or int(exp) < time.time():
        return None
    return uid_


# --- tiny in-memory rate limiter (single process; use Redis when scaling out) ---
_hits: dict[str, list[float]] = {}


def rate_limit(key: str, limit: int, window: int = 3600):
    t = time.time()
    h = [x for x in _hits.get(key, []) if x > t - window]
    if len(h) >= limit:
        raise HTTPException(429, "Too many requests, try again later")
    h.append(t)
    _hits[key] = h
