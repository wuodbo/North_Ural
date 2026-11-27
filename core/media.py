import io

import config
import dbconnect as db
from core import audit, auth, rbac

KINDS = {"guide": ("guide_photo", "guide_id"), "tour": ("tour_photo", "tour_id")}


class MediaError(Exception):

    def __init__(self, key, **params):
        super().__init__(key)
        self.key, self.params = key, params


def _spec(kind):
    if kind not in KINDS:
        raise ValueError("kind must be 'guide' or 'tour'")
    return KINDS[kind]


# права
def can_edit(user, kind, owner_id) -> bool:
    role = (user or {}).get("role")
    if role == "admin":
        return True
    if role != "guide":
        return False
    if kind == "guide":
        r = db.one("SELECT 1 FROM guide WHERE id=%s AND user_id=%s AND deleted_at IS NULL", (owner_id, user["id"]))
    else:
        r = db.one("SELECT 1 FROM tour t JOIN guide g ON g.id=t.guide_id WHERE t.id=%s AND g.user_id=%s AND t.deleted_at IS NULL",
                   (owner_id, user["id"]))
    return bool(r)


# чтение
def get(kind, owner_id):
    table, col = _spec(kind)
    r = db.one(f"SELECT data, mime, updated_at FROM `{table}` WHERE `{col}`=%s", (owner_id,))
    return (bytes(r["data"]), r["mime"], r["updated_at"]) if r else None


def has(kind, owner_id) -> bool:
    table, col = _spec(kind)
    return bool(db.one(f"SELECT 1 FROM `{table}` WHERE `{col}`=%s", (owner_id,)))


# обработка
def prepare(raw: bytes) -> bytes:
    if not raw:
        raise MediaError("photo_err_empty")
    if len(raw) > config.PHOTO_MAX_INPUT_MB * 1024 * 1024:
        raise MediaError("photo_err_big", mb=config.PHOTO_MAX_INPUT_MB)
    from PIL import Image, ImageOps, UnidentifiedImageError
    Image.MAX_IMAGE_PIXELS = 60_000_000                    # защита от «бомб декомпрессии»
    try:
        img = Image.open(io.BytesIO(raw))
        img.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise MediaError("photo_err_format")
    img = ImageOps.exif_transpose(img)
    if img.mode in ("RGBA", "LA", "P"):                    # прозрачность → на белый фон (в JPEG её нет)
        img = img.convert("RGBA")
        bg = Image.new("RGB", img.size, (255, 255, 255))
        bg.paste(img, mask=img.split()[-1])
        img = bg
    else:
        img = img.convert("RGB")
    img.thumbnail((config.PHOTO_MAX_SIDE, config.PHOTO_MAX_SIDE))
    quality = 88
    while True:
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=quality, optimize=True)
        if buf.tell() <= config.PHOTO_MAX_STORED_KB * 1024 or quality <= 50:
            return buf.getvalue()
        quality -= 8


# запись
def set_photo(user, kind, owner_id, raw: bytes):
    if not can_edit(user, kind, owner_id):
        raise rbac.PermissionDenied("photo: нет прав")
    data = prepare(raw)
    table, col = _spec(kind)
    with db.transaction() as cur:
        cur.execute(f"INSERT INTO `{table}`(`{col}`, mime, data, size_bytes, updated_by) VALUES (%s,'image/jpeg',%s,%s,%s) "
                    "ON DUPLICATE KEY UPDATE mime=VALUES(mime), data=VALUES(data), size_bytes=VALUES(size_bytes), updated_by=VALUES(updated_by)",
                    (owner_id, data, len(data), user["id"]))
        audit.log(auth.actor(user), "update", f"{kind}_photo", owner_id, new={"size_bytes": len(data)}, cur=cur)
    return len(data)


def remove_photo(user, kind, owner_id):
    if not can_edit(user, kind, owner_id):
        raise rbac.PermissionDenied("photo: нет прав")
    table, col = _spec(kind)
    with db.transaction() as cur:
        cur.execute(f"DELETE FROM `{table}` WHERE `{col}`=%s", (owner_id,))
        if cur.rowcount:
            audit.log(auth.actor(user), "delete", f"{kind}_photo", owner_id, cur=cur)
