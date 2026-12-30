import datetime as dt
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from ..config import settings
from sqlalchemy.orm import Session
from .. import storage
from ..db import get_db
from ..models import User, ConsentRecord, Image, AuditLog, now
from ..schemas import RegisterIn, LoginIn, ProfileIn, ConsentIn, DeleteIn
from ..security import hash_password, verify_password, current_user, rate_limit, set_session, clear_session

router = APIRouter(prefix="/api/v1", tags=["auth"])
_DUMMY = hash_password("dummy-password-for-timing")


def public(u: User) -> dict:
    return {"id": u.id, "email": u.email, "display_name": u.display_name, "role": u.role,
            "training_consent": u.training_consent, "created_at": u.created_at.isoformat()}


@router.post("/auth/register", status_code=201)
def register(body: RegisterIn, request: Request, response: Response, db: Session = Depends(get_db)):
    rate_limit("reg:" + (request.client.host if request.client else "?"), settings.register_limit)
    if db.scalar(select(User).where(User.email == body.email)):
        raise HTTPException(409, "Email already registered")
    u = User(email=body.email, password_hash=hash_password(body.password), display_name=body.display_name, role="USER")
    db.add(u)
    try:
        db.commit()
    except IntegrityError:  # two simultaneous sign-ups with the same email: the unique index decides, loser gets 409
        db.rollback()
        raise HTTPException(409, "Email already registered")
    set_session(response, u)
    return {"user": public(u)}


@router.post("/auth/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    rate_limit("login:" + (request.client.host if request.client else "?"), 20, 600)
    email = body.email.strip().lower()[:255]
    rate_limit("loginacct:" + email, 8, 900)  # per-account throttle against distributed brute force
    u = db.scalar(select(User).where(User.email == email))
    ok = verify_password(u.password_hash if u else _DUMMY, body.password)
    if not u or not ok:
        raise HTTPException(401, "Invalid email or password")
    if u.is_blocked:
        raise HTTPException(403, "Account blocked")
    u.last_login_at = now()
    db.commit()
    # the client redirects by `role` returned from the database; every admin API re-checks it server-side
    set_session(response, u)
    return {"user": public(u)}


@router.post("/auth/logout", status_code=204)
def logout(response: Response, u: User = Depends(current_user), db: Session = Depends(get_db)):
    u.token_version += 1  # kills every token issued so far (a stolen copy stops working too)
    db.commit()
    clear_session(response)


@router.get("/users/me")
def me(u: User = Depends(current_user)):
    return public(u)


@router.patch("/users/me")
def update_me(body: ProfileIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    u.display_name = body.display_name
    db.commit()
    return public(u)


@router.put("/users/me/consent")
def consent(body: ConsentIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    u.training_consent = body.enabled
    db.add(ConsentRecord(user_id=u.id, granted=body.enabled))
    db.commit()
    return public(u)


@router.post("/users/me/delete", status_code=204)
def delete_account(body: DeleteIn, response: Response, u: User = Depends(current_user), db: Session = Depends(get_db)):
    rate_limit("del:" + u.id, 5, 900)
    if not verify_password(u.password_hash, body.password):
        raise HTTPException(403, "Password incorrect")
    for img in db.scalars(select(Image).where(Image.user_id == u.id)).all():
        storage.delete_file(img)
    db.add(AuditLog(actor_id=None, action="account_deleted_by_user"))
    clear_session(response)
    db.delete(u)  # FK ON DELETE CASCADE removes rows (SQLite needs PRAGMA; handled in main)
    db.commit()
