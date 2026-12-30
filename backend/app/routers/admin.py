"""Admin API. By design it imports NO image/storage code and returns NO image ids, keys or URLs."""
import datetime as dt
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select, func, distinct
from sqlalchemy.orm import Session
from ai.vton.adapter import adapter
from ..db import get_db
from ..models import User, Job, PageEvent, AuditLog, Image, now
from ..schemas import TrackIn
from ..security import admin_user, optional_user, rate_limit

router = APIRouter(prefix="/api/v1", tags=["admin"])


@router.post("/analytics/track", status_code=204)
def track(body: TrackIn, request: Request, u: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    rate_limit("track:" + (request.client.host if request.client else "?"), 600)
    db.add(PageEvent(session_id=body.session_id, user_id=u.id if u else None, path=body.path[:120]))
    db.commit()


def _since(days): return now() - dt.timedelta(days=days)


@router.get("/admin/overview")
def overview(a: User = Depends(admin_user), db: Session = Depends(get_db)):
    c = lambda q: db.scalar(q) or 0
    days = {}
    for r in db.execute(select(func.date(User.created_at), func.count()).where(User.created_at >= _since(30)).group_by(func.date(User.created_at))):
        days[str(r[0])] = r[1]
    jobs = {}
    for kind, status, n in db.execute(select(Job.kind, Job.status, func.count()).group_by(Job.kind, Job.status)):
        jobs.setdefault(kind, {})[status] = n

    def traffic(d):
        f = PageEvent.created_at >= _since(d)
        return {"visitors": c(select(func.count(distinct(PageEvent.session_id))).where(f)),
                "page_views": c(select(func.count()).select_from(PageEvent).where(f)),
                "active_users": c(select(func.count(distinct(PageEvent.user_id))).where(f, PageEvent.user_id.is_not(None)))}
    return {
        "users": {"total": c(select(func.count()).select_from(User)),
                  "blocked": c(select(func.count()).select_from(User).where(User.is_blocked)),
                  "active_30d": c(select(func.count()).select_from(User).where(User.last_login_at >= _since(30))),
                  "signups_per_day_30d": days},
        "feature_usage": {"vton_jobs": sum(jobs.get("vton", {}).values()), "makeup_jobs": sum(jobs.get("makeup", {}).values())},
        "job_outcomes": jobs,
        "traffic": {"daily": traffic(1), "weekly": traffic(7), "monthly": traffic(30)},
        "storage": {"total_bytes": c(select(func.coalesce(func.sum(Image.size), 0))), "image_count": c(select(func.count()).select_from(Image))},
    }


@router.get("/admin/users")
def users(a: User = Depends(admin_user), db: Session = Depends(get_db)):
    def mask(e):
        n, d = e.split("@", 1)
        return n[:2] + "***@" + d
    return [{"id": u.id, "email": mask(u.email), "role": u.role, "is_blocked": u.is_blocked,
             "created_at": u.created_at.isoformat(), "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None}
            for u in db.scalars(select(User).order_by(User.created_at.desc()).limit(500))]


def _set_block(uid: str, blocked: bool, a: User, db: Session):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "Not found")
    if u.role == "ADMIN":
        raise HTTPException(400, "Administrators cannot be blocked")
    u.is_blocked = blocked
    db.add(AuditLog(actor_id=a.id, action="user_blocked" if blocked else "user_unblocked", target_id=u.id))
    db.commit()
    return {"id": u.id, "is_blocked": u.is_blocked}


@router.post("/admin/users/{uid}/block")
def block(uid: str, a: User = Depends(admin_user), db: Session = Depends(get_db)):
    return _set_block(uid, True, a, db)


@router.post("/admin/users/{uid}/unblock")
def unblock(uid: str, a: User = Depends(admin_user), db: Session = Depends(get_db)):
    return _set_block(uid, False, a, db)


@router.get("/admin/audit")
def audit(a: User = Depends(admin_user), db: Session = Depends(get_db)):
    return [{"action": r.action, "actor_id": r.actor_id, "target_id": r.target_id, "at": r.created_at.isoformat()}
            for r in db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(200))]


@router.get("/admin/system")
def system(a: User = Depends(admin_user), db: Session = Depends(get_db)):
    ok, msg = adapter.available()
    db.execute(select(1))
    return {"database": "ok", "makeup_engine": "loaded-on-demand (CPU)", "vton": {"available": ok, "message": msg, "engine": adapter.engine()},
            "queued_jobs": db.scalar(select(func.count()).select_from(Job).where(Job.status.in_(["queued", "running"])))}
