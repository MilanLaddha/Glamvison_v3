from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from .. import storage
from ..db import get_db
from ..models import Image, User, Job
from ..security import current_user, sign_image, verify_image_token

router = APIRouter(prefix="/api/v1/gallery", tags=["gallery"])
RESULT_KINDS = ("vton_result", "makeup_result")


def url_for(user_id: str, image_id: str | None) -> str | None:
    return f"/api/v1/gallery/files/{image_id}?t={sign_image(user_id, image_id)}" if image_id else None


@router.get("")
def list_creations(u: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Image).where(Image.user_id == u.id, Image.kind.in_(RESULT_KINDS))
                      .order_by(Image.created_at.desc())).all()
    return [{"id": r.id, "kind": r.kind, "created_at": r.created_at.isoformat(), "url": url_for(u.id, r.id)} for r in rows]


@router.get("/files/{image_id}")
def get_file(image_id: str, t: str, db: Session = Depends(get_db)):
    """Token is signed, expires, and is bound to the owner. We also re-check ownership in the DB."""
    owner = verify_image_token(t, image_id)
    img = db.get(Image, image_id)
    if not owner or not img or img.user_id != owner:
        raise HTTPException(404, "Not found")
    return Response(storage.read_image(img), media_type=img.mime,
                    headers={"Cache-Control": "private, max-age=60", "X-Content-Type-Options": "nosniff"})


@router.delete("/{image_id}", status_code=204)
def delete(image_id: str, u: User = Depends(current_user), db: Session = Depends(get_db)):
    img = db.get(Image, image_id)
    if not img or img.user_id != u.id:
        raise HTTPException(404, "Not found")
    storage.delete_image(db, img)
