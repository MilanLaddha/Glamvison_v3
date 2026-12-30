"""Private encrypted object storage. Files are Fernet-encrypted on disk and never served statically.
Swap this module for an S3 implementation (private bucket + SSE) exposing the same functions."""
import base64, hashlib, io, os, uuid
from cryptography.fernet import Fernet, MultiFernet
from fastapi import HTTPException, UploadFile
from PIL import Image as PILImage, ImageOps
from sqlalchemy.orm import Session
from .config import settings
from .models import Image

def _build_fernet() -> MultiFernet:
    if settings.encryption_keys:
        return MultiFernet([Fernet(k.strip().encode()) for k in settings.encryption_keys.split(",") if k.strip()])
    # development fallback only (production refuses to start without ENCRYPTION_KEYS)
    return MultiFernet([Fernet(base64.urlsafe_b64encode(hashlib.sha256(("storage:" + settings.secret_key).encode()).digest()))])


_fernet = _build_fernet()
ALLOWED = {"JPEG", "PNG", "WEBP"}


async def read_upload(f: UploadFile) -> bytes:
    """Read an upload in chunks and stop as soon as the size limit is exceeded (no unbounded memory use)."""
    limit, buf = settings.max_upload_mb * 1024 * 1024, bytearray()
    while chunk := await f.read(65536):
        buf += chunk
        if len(buf) > limit:
            raise HTTPException(413, f"Image larger than {settings.max_upload_mb} MB")
    return bytes(buf)


def validate_and_clean(data: bytes) -> tuple[bytes, str]:
    """Verify real image, apply EXIF rotation, strip metadata, cap resolution, re-encode."""
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"Image larger than {settings.max_upload_mb} MB")
    try:
        PILImage.open(io.BytesIO(data)).verify()
        img = PILImage.open(io.BytesIO(data))
        if img.format not in ALLOWED:
            raise ValueError
        if img.size[0] * img.size[1] > settings.max_pixels:  # decompression-bomb guard (checked from the header)
            raise HTTPException(413, "Image dimensions too large")
        img = ImageOps.exif_transpose(img).convert("RGB")
    except HTTPException:
        raise
    except PILImage.DecompressionBombError:
        raise HTTPException(413, "Image dimensions too large")
    except Exception:
        raise HTTPException(400, "Unsupported or corrupt image (use JPEG, PNG or WEBP)")
    img.thumbnail((settings.max_image_side, settings.max_image_side))
    out = io.BytesIO()
    img.save(out, "JPEG", quality=92)  # re-encoding drops EXIF/GPS
    return out.getvalue(), "image/jpeg"


def put_image(db: Session, user_id: str, raw: bytes, kind: str, clean: bool = True) -> Image:
    data, mime = validate_and_clean(raw) if clean else (raw, "image/jpeg")
    key = f"{user_id}/{uuid.uuid4().hex}.bin"
    path = os.path.join(settings.storage_dir, key)
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)  # owner-only, even if the process umask is lax
    with os.fdopen(fd, "wb") as f:
        f.write(_fernet.encrypt(data))
    row = Image(user_id=user_id, key=key, kind=kind, mime=mime, size=len(data))
    db.add(row)
    db.commit()
    return row


def read_image(img: Image) -> bytes:
    with open(os.path.join(settings.storage_dir, img.key), "rb") as f:
        return _fernet.decrypt(f.read())


def delete_file(img: Image):
    try:
        os.remove(os.path.join(settings.storage_dir, img.key))
    except FileNotFoundError:
        pass


def delete_image(db: Session, img: Image):
    delete_file(img)
    db.delete(img)
    db.commit()
