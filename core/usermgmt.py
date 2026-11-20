import dbconnect as db
from core import audit, auth, notify, rbac, security


def _user(uid):
    u = db.one("SELECT * FROM app_user WHERE id=%s", (uid,))
    if not u:
        raise ValueError("Пользователь не найден")
    return u


def _admin_only(by):
    rbac.require(by["role"], "user", "update")


def set_role(by: dict, uid: int, role: str):
    _admin_only(by)
    if role not in ("tourist", "guide", "admin"):
        raise ValueError("Недопустимая роль")
    u = _user(uid)
    if u["role"] == "admin" and role != "admin":
        n = db.one("SELECT COUNT(*) n FROM app_user WHERE role='admin' AND deleted_at IS NULL AND is_blocked=0")["n"]
        if n <= 1:
            raise ValueError("Нельзя убрать роль у последнего администратора")
    with db.transaction() as cur:
        cur.execute("UPDATE app_user SET role=%s WHERE id=%s", (role, uid))
        audit.log(auth.actor(by), "admin", "user", uid, {"role": u["role"]}, {"role": role}, cur)
    auth.revoke_all(uid, auth.actor(by))     # права изменились — пусть войдёт заново


def set_blocked(by: dict, uid: int, blocked: bool):
    _admin_only(by)
    if uid == by["id"] and blocked:
        raise ValueError("Нельзя заблокировать самого себя")
    with db.transaction() as cur:
        cur.execute("UPDATE app_user SET is_blocked=%s, failed_attempts=0, locked_until=NULL WHERE id=%s", (int(blocked), uid))
        audit.log(auth.actor(by), "admin", "user", uid, new={"is_blocked": int(blocked)}, cur=cur)
    if blocked:
        auth.revoke_all(uid, auth.actor(by))


def reset_password(by: dict, uid: int) -> str:
    _admin_only(by)
    tmp = security.random_password()
    with db.transaction() as cur:
        cur.execute("UPDATE app_user SET password_hash=%s, must_change_password=1, failed_attempts=0, locked_until=NULL WHERE id=%s",
                    (security.hash_password(tmp), uid))
        audit.log(auth.actor(by), "admin", "user", uid, new={"password": "reset by admin"}, cur=cur)
        notify.send(uid, "system", "Пароль сброшен администратором", "Смените пароль после входа.", cur)
    auth.revoke_all(uid, auth.actor(by))
    return tmp


def reset_2fa(by: dict, uid: int):
    _admin_only(by)
    with db.transaction() as cur:
        cur.execute("UPDATE app_user SET totp_enabled=0, totp_secret=NULL WHERE id=%s", (uid,))
        cur.execute("DELETE FROM backup_code WHERE user_id=%s", (uid,))
        audit.log(auth.actor(by), "admin", "user", uid, new={"totp": "reset"}, cur=cur)
    auth.revoke_all(uid, auth.actor(by))


def update_profile(by: dict, uid: int, **fields):
    _admin_only(by)
    allowed = {"first_name", "last_name", "email", "phone", "language"}
    data = {k: v for k, v in fields.items() if k in allowed}
    if not data:
        return
    old = _user(uid)
    sets = ", ".join(f"{k}=%s" for k in data)
    with db.transaction() as cur:
        cur.execute(f"UPDATE app_user SET {sets} WHERE id=%s", (*data.values(), uid))
        o, n = audit.diff(old, data)
        audit.log(auth.actor(by), "update", "user", uid, o, n, cur)
