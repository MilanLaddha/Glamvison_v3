import asyncio
import json
import math
import re
import cv2
import numpy as np
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session
from ai.makeup import engine as mk
from ai.recommendations import suitability
from ai.vton.adapter import adapter, VTONError
from .. import storage
from ..config import settings
from ..db import get_db, SessionLocal
from ..models import Job, Image, User, now
from ..security import current_user, rate_limit
from .gallery import url_for

router = APIRouter(prefix="/api/v1", tags=["jobs"])


def job_out(j: Job) -> dict:
    return {"id": j.id, "kind": j.kind, "status": j.status, "model_version": j.model_version, "error": j.error,
            "created_at": j.created_at.isoformat(), "result_url": url_for(j.user_id, j.result_image_id),
            "source_url": url_for(j.user_id, j.source_image_id),
            "recommendation": j.params.get("recommendation")}


def _decode(b: bytes) -> np.ndarray:
    return cv2.imdecode(np.frombuffer(b, np.uint8), cv2.IMREAD_COLOR)


_HEX = re.compile(r"#[0-9A-Fa-f]{6}")


def _parse_selections(raw: str) -> dict:
    """Strictly validate makeup input; anything malformed is a 422, never a server error."""
    try:
        d = json.loads(raw)
    except Exception:
        raise HTTPException(422, "selections must be valid JSON")
    if not isinstance(d, dict) or len(d) > len(mk.CATEGORIES):
        raise HTTPException(422, "selections must be an object keyed by makeup category")
    out = {}
    for k, v in d.items():
        if k not in mk.CATEGORIES:
            raise HTTPException(422, f"unknown makeup category {k}")
        if not v:
            continue
        if not isinstance(v, dict):
            raise HTTPException(422, f"{k}: settings must be an object")
        shade = v.get("shade", "")
        if isinstance(shade, str) and _HEX.fullmatch(shade):
            hex_ = shade
        elif isinstance(shade, str) and shade in mk.SHADES[k]:
            hex_ = mk.SHADES[k][shade]
        elif shade in ("", None):
            hex_ = next(iter(mk.SHADES[k].values()))
        else:
            raise HTTPException(422, f"{k}: unknown shade")
        try:
            inten = float(v.get("intensity", 0.6))
        except (TypeError, ValueError):
            raise HTTPException(422, f"{k}: intensity must be a number between 0 and 1")
        if not math.isfinite(inten):
            raise HTTPException(422, f"{k}: intensity must be a number between 0 and 1")
        entry = {"shade": hex_, "intensity": min(max(inten, 0.0), 1.0)}
        if k == "lips":
            t = v.get("type", "lipstick")
            if t not in mk.LIP_TYPES:
                raise HTTPException(422, f"lips: type must be one of {list(mk.LIP_TYPES)}")
            entry["type"] = t
        out[k] = entry
    if not out:
        raise HTTPException(422, "Select at least one makeup category")
    return out


def _profile(raw: str) -> dict:
    try:
        return suitability.parse(json.loads(raw or "{}"))
    except (ValueError, TypeError, AttributeError):
        raise HTTPException(422, "Invalid profile")


@router.get("/makeup/shades")
def shades():
    return {"categories": mk.CATEGORIES, "shades": mk.SHADES, "lip_types": list(mk.LIP_TYPES)}


@router.post("/makeup/preview")
async def preview(file: UploadFile = File(...), selections: str = Form(...), u: User = Depends(current_user)):
    """Low-resolution preview through the SAME pipeline as the final render. Not stored."""
    rate_limit("prev:" + u.id, 300)
    sel = _parse_selections(selections)
    raw = await storage.read_upload(file)

    def render() -> bytes:
        clean, _ = storage.validate_and_clean(raw)
        img = _decode(clean)
        s = 480 / max(img.shape[:2])
        if s < 1:
            img = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        return cv2.imencode(".jpg", mk.apply(img, sel), [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes()
    try:
        out = await asyncio.to_thread(render)  # CPU-bound: never run on the event loop
    except mk.NoFaceError as e:
        raise HTTPException(422, str(e))
    return Response(out, media_type="image/jpeg")


def _finish(db: Session, job: Job, result: bytes | None, error: str = "", version: str = ""):
    if result is not None:
        img = storage.put_image(db, job.user_id, result, "makeup_result" if job.kind == "makeup" else "vton_result", clean=False)
        job.result_image_id, job.status = img.id, "done"
    else:
        job.status, job.error = "failed", error
    job.model_version, job.finished_at = version or job.model_version, now()
    db.commit()


def run_makeup(job_id: str):
    db = SessionLocal()
    try:
        job = db.get(Job, job_id)
        job.status = "running"
        db.commit()
        try:
            src = storage.read_image(db.get(Image, job.source_image_id))
            res = mk.apply(_decode(src), job.params["selections"])
            _finish(db, job, cv2.imencode(".jpg", res, [cv2.IMWRITE_JPEG_QUALITY, 95])[1].tobytes(), version=settings.makeup_model_version)
        except mk.NoFaceError as e:
            _finish(db, job, None, str(e))
        except Exception as e:  # noqa
            _finish(db, job, None, f"Processing failed: {e.__class__.__name__}")
    finally:
        db.close()


def run_vton(job_id: str):
    db = SessionLocal()
    try:
        job = db.get(Job, job_id)
        job.status = "running"
        db.commit()
        try:
            person = storage.read_image(db.get(Image, job.source_image_id))
            garment = storage.read_image(db.get(Image, job.params["garment_image_id"]))
            if job.params.get("garment_type") == "worn":
                garment = adapter.extract(garment)
            data, ver = adapter.run(person, garment, job.params["category"], job.params.get("description", "a garment"))
            job.params = {**job.params, "recommendation": suitability.clothing(job.params.get("profile", {}), garment)}
            _finish(db, job, data, version=ver)
        except VTONError as e:
            _finish(db, job, None, str(e))
        except Exception as e:  # noqa
            _finish(db, job, None, f"Processing failed: {e.__class__.__name__}")
    finally:
        db.close()


@router.post("/makeup/jobs", status_code=202)
async def makeup_job(bg: BackgroundTasks, file: UploadFile = File(...), selections: str = Form(...), profile: str = Form(""),
                     u: User = Depends(current_user), db: Session = Depends(get_db)):
    rate_limit("job:" + u.id, settings.jobs_per_hour)
    sel = _parse_selections(selections)
    src = await asyncio.to_thread(storage.put_image, db, u.id, await storage.read_upload(file), "photo")
    job = Job(user_id=u.id, kind="makeup", params={"selections": sel, "recommendation": suitability.makeup(_profile(profile), sel)}, source_image_id=src.id)
    db.add(job)
    db.commit()
    bg.add_task(run_makeup, job.id)
    return job_out(job)


@router.post("/vton/jobs", status_code=202)
async def vton_job(bg: BackgroundTasks, person: UploadFile = File(...), garment: UploadFile = File(...),
                   category: str = Form("upper"), description: str = Form("a garment", max_length=120), profile: str = Form(""),
                   garment_type: str = Form("flat"),
                   u: User = Depends(current_user), db: Session = Depends(get_db)):
    if category != "upper":  # the official IDM-VTON demo pipeline only handles upper-body garments
        raise HTTPException(422, "Only upper-body garments are supported by the current try-on model")
    if garment_type not in ("flat", "worn"):
        raise HTTPException(422, "garment_type must be 'flat' or 'worn'")
    if garment_type == "worn" and not adapter.extractor_url():
        raise HTTPException(422, "Worn-garment mode needs the garment extractor service, which is not configured")
    rate_limit("job:" + u.id, settings.jobs_per_hour)
    p = await asyncio.to_thread(storage.put_image, db, u.id, await storage.read_upload(person), "photo")
    g = await asyncio.to_thread(storage.put_image, db, u.id, await storage.read_upload(garment), "garment")
    job = Job(user_id=u.id, kind="vton", params={"garment_image_id": g.id, "garment_type": garment_type, "category": category, "description": description.strip() or "a garment", "profile": _profile(profile)},
              source_image_id=p.id, model_version=adapter.name)
    db.add(job)
    db.commit()
    bg.add_task(run_vton, job.id)
    return job_out(job)


@router.get("/jobs/{job_id}")
def get_job(job_id: str, u: User = Depends(current_user), db: Session = Depends(get_db)):
    j = db.get(Job, job_id)
    if not j or j.user_id != u.id:
        raise HTTPException(404, "Not found")
    return job_out(j)


@router.get("/jobs")
def my_jobs(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return [job_out(j) for j in db.scalars(select(Job).where(Job.user_id == u.id).order_by(Job.created_at.desc()).limit(50))]


@router.get("/vton/status")
def vton_status(u: User = Depends(current_user)):
    ok, msg = adapter.available()
    return {"available": ok, "message": msg, "engine": adapter.engine()}
