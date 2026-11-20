import hashlib
import re
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import config
import dbconnect as db
from core import audit, crypto, logs, notify, security

log = logs.get("auth")
_DUMMY_HASH = security.hash_password("dummy-password-1", rounds=4)   # выравнивает время ответа для несуществующих логинов


@dataclass
class LoginResult:
    state: str                 
    user: dict = None
    message: str = ""          # ключ i18n
    minutes_left: int = 0


@dataclass
class Session:
    id: int
    token: str
    user: dict
    second_factor_ok: bool = False

    @property
    def role(self):
        return self.user["role"]


def actor(user):
    return {"id": user["id"], "login": user["login"]} if user else None


def _now():
    return datetime.now().replace(microsecond=0)


def _record_attempt(login, success, client):
    db.execute("INSERT INTO login_attempt(login, success, client_info) VALUES (%s,%s,%s)", (login[:50], int(success), client))


# вход
def login(login_: str, password: str, client: str = "desktop") -> LoginResult:
    login_ = (login_ or "").strip()
    user = db.one("SELECT * FROM app_user WHERE login=%s AND deleted_at IS NULL", (login_,))
    if not user:
        security.verify_password(password or "", _DUMMY_HASH)
        _record_attempt(login_, False, client)
        log.warning("Неудачный вход: неизвестный логин %s", login_)
        return LoginResult("invalid", message="err_login")
    if user["is_blocked"]:
        return LoginResult("blocked", user, "err_blocked")
    if user["locked_until"] and user["locked_until"] > _now():
        mins = int((user["locked_until"] - _now()).total_seconds() // 60) + 1
        return LoginResult("locked", user, "err_locked", mins)
    if not security.verify_password(password or "", user["password_hash"]):
        return _fail(user, client)
    db.execute("UPDATE app_user SET failed_attempts=0, locked_until=NULL WHERE id=%s", (user["id"],))
    _record_attempt(login_, True, client)
    if user["totp_enabled"]:
        return LoginResult("totp_required", user)
    if user["role"] == "admin":            # админ-панель: 2FA обязательна
        return LoginResult("totp_setup_required", user)
    return LoginResult("ok", user)


def _fail(user, client):
    attempts = user["failed_attempts"] + 1
    locked = None
    if attempts >= config.MAX_FAILED_ATTEMPTS:
        locked = _now() + timedelta(minutes=config.LOCK_MINUTES)
        attempts = 0
        log.warning("Пользователь %s заблокирован на %s мин. (перебор пароля)", user["login"], config.LOCK_MINUTES)
    db.execute("UPDATE app_user SET failed_attempts=%s, locked_until=%s WHERE id=%s", (attempts, locked, user["id"]))
    _record_attempt(user["login"], False, client)
    audit.log(actor(user), "login_failed", "user", user["id"])
    if locked:
        return LoginResult("locked", user, "err_locked", config.LOCK_MINUTES)
    return LoginResult("invalid", user, "err_login")


def complete_totp(user_id: int, code: str, client: str = "desktop"):
    user = db.one("SELECT * FROM app_user WHERE id=%s", (user_id,))
    if not user or not user["totp_enabled"]:
        return None
    ok = security.verify_totp(crypto.decrypt(user["totp_secret"]), code) or _use_backup_code(user_id, code)
    if not ok:
        res = _fail(user, client)
        log.warning("Неверный код 2FA для %s", user["login"])
        return None
    return _open_session(user, True, client)


def _use_backup_code(user_id, code) -> bool:
    code = security.normalize_code(code)
    if len(code) < 8:
        return False
    for r in db.query("SELECT id, code_hash FROM backup_code WHERE user_id=%s AND used_at IS NULL", (user_id,)):
        if security.verify_password(code, r["code_hash"]):
            db.execute("UPDATE backup_code SET used_at=NOW() WHERE id=%s", (r["id"],))
            audit.log({"id": user_id, "login": "?"}, "admin", "backup_code", r["id"], new={"used": True})
            return True
    return False


# подключение 2FA
def totp_enroll_begin(user_id: int):
    user = db.one("SELECT login FROM app_user WHERE id=%s", (user_id,))
    secret = security.new_totp_secret()
    db.execute("UPDATE app_user SET totp_secret=%s, totp_enabled=0 WHERE id=%s", (crypto.encrypt(secret), user_id))
    return secret, security.totp_uri(user["login"], secret)


def totp_enroll_confirm(user_id: int, code: str, client: str = "desktop"):
    user = db.one("SELECT * FROM app_user WHERE id=%s", (user_id,))
    if not user["totp_secret"] or not security.verify_totp(crypto.decrypt(user["totp_secret"]), code):
        return None, []
    db.execute("UPDATE app_user SET totp_enabled=1 WHERE id=%s", (user_id,))
    codes = regenerate_backup_codes(user_id)
    audit.log(actor(user), "admin", "user", user_id, new={"totp_enabled": 1})
    user["totp_enabled"] = 1
    return _open_session(user, True, client), codes


def disable_totp(user_id: int, password: str) -> bool:
    user = db.one("SELECT * FROM app_user WHERE id=%s", (user_id,))
    if not user or user["role"] == "admin" or not user["totp_enabled"]:
        return False
    if not security.verify_password(password, user["password_hash"]):
        return False
    with db.transaction() as cur:
        cur.execute("UPDATE app_user SET totp_enabled=0, totp_secret=NULL WHERE id=%s", (user_id,))
        cur.execute("DELETE FROM backup_code WHERE user_id=%s", (user_id,))
        audit.log(actor(user), "admin", "user", user_id, new={"totp": "disabled_by_user"}, cur=cur)
    return True


def regenerate_backup_codes(user_id: int) -> list:
    codes = security.new_backup_codes()
    with db.transaction() as cur:
        cur.execute("DELETE FROM backup_code WHERE user_id=%s", (user_id,))
        for c in codes:
            cur.execute("INSERT INTO backup_code(user_id, code_hash) VALUES (%s,%s)",
                        (user_id, security.hash_password(security.normalize_code(c), rounds=8)))
    return codes


# сессии
def _open_session(user, second_ok: bool, client: str) -> Session:
    token = secrets.token_urlsafe(32)
    sid = db.execute(
        "INSERT INTO user_session(user_id, token_hash, client_info, second_factor_ok, expires_at) VALUES (%s,%s,%s,%s,%s)",
        (user["id"], hashlib.sha256(token.encode()).hexdigest(), client, int(second_ok),
         _now() + timedelta(hours=config.SESSION_HOURS)))
    db.execute("UPDATE app_user SET last_login_at=NOW() WHERE id=%s", (user["id"],))
    audit.log(actor(user), "login", "user", user["id"])
    notify.ensure_settings(user["id"])
    log.info("Вход: %s (%s)", user["login"], user["role"])
    return Session(sid, token, user, second_ok)


def open_session_no_2fa(user: dict, client: str = "desktop") -> Session:
    return _open_session(user, False, client)


def validate(session: Session) -> bool:
    r = db.one("SELECT s.revoked_at, s.expires_at, u.is_blocked, u.deleted_at FROM user_session s "
               "JOIN app_user u ON u.id=s.user_id WHERE s.id=%s", (session.id,))
    return bool(r and not r["revoked_at"] and r["expires_at"] > _now() and not r["is_blocked"] and not r["deleted_at"])


def logout(session: Session):
    db.execute("UPDATE user_session SET revoked_at=NOW() WHERE id=%s", (session.id,))
    audit.log(actor(session.user), "logout", "user", session.user["id"])


def sessions_of(user_id: int):
    return db.query("SELECT id, client_info, created_at, last_seen_at, expires_at, revoked_at FROM user_session "
                    "WHERE user_id=%s AND revoked_at IS NULL AND expires_at > NOW() ORDER BY id DESC", (user_id,))


def revoke_all(user_id: int, by=None) -> int:
    with db.transaction() as cur:
        cur.execute("UPDATE user_session SET revoked_at=NOW() WHERE user_id=%s AND revoked_at IS NULL", (user_id,))
        n = cur.rowcount
        audit.log(by, "admin", "user_session", user_id, new={"revoked": n}, cur=cur)
    return n


# пароли и регистрация
def change_password(user_id: int, old: str, new: str) -> list:
    user = db.one("SELECT * FROM app_user WHERE id=%s", (user_id,))
    if not security.verify_password(old, user["password_hash"]):
        return ["err_old_password"]
    errs = security.password_errors(new)
    if errs:
        return errs
    db.execute("UPDATE app_user SET password_hash=%s, must_change_password=0 WHERE id=%s",
               (security.hash_password(new), user_id))
    audit.log(actor(user), "update", "user", user_id, new={"password": "changed"})
    return []


_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_PHONE_RE = re.compile(r"^\+?\d{10,15}$")


def register_tourist(login_, password, first, last, email, phone=None) -> list:
    errs = []
    if len(login_.strip()) < 3:
        errs.append("err_login_short")
    errs += security.password_errors(password)
    if not first.strip() or not last.strip():
        errs.append("err_name")
    if not _EMAIL_RE.match(email or ""):
        errs.append("err_email")
    if phone and not _PHONE_RE.match(phone):
        errs.append("err_phone")
    if errs:
        return errs
    try:
        with db.transaction() as cur:
            cur.execute("INSERT INTO app_user(login,password_hash,role,first_name,last_name,email,phone) "
                        "VALUES (%s,%s,'tourist',%s,%s,%s,%s)",
                        (login_.strip(), security.hash_password(password), first.strip(), last.strip(), email.strip(), phone or None))
            uid = cur.lastrowid
            cur.execute("INSERT INTO tourist(user_id) VALUES (%s)", (uid,))
            audit.log({"id": uid, "login": login_}, "create", "user", uid, new={"login": login_, "role": "tourist"}, cur=cur)
    except Exception as e:
        if getattr(e, "args", [None])[0] == 1062:
            return ["err_duplicate"]
        raise
    return []
