import json
from datetime import datetime

import dbconnect as db

SENSITIVE = {"password_hash", "totp_secret", "secret_enc", "password", "code_hash", "token_hash"}


def _clean(d):
    if d is None:
        return None
    return {k: ("***" if k in SENSITIVE else v) for k, v in dict(d).items()}


def _dump(d):
    d = _clean(d)
    return None if d is None else json.dumps(d, ensure_ascii=False, default=str)


def diff(old: dict, new: dict):
    keys = [k for k in new if str(old.get(k)) != str(new.get(k))]
    return {k: old.get(k) for k in keys}, {k: new.get(k) for k in keys}


def log(actor, action, entity, entity_id=None, old=None, new=None, cur=None):
    sql = ("INSERT INTO audit_log(user_id, user_login, action, entity, entity_id, old_data, new_data) "
           "VALUES (%s,%s,%s,%s,%s,%s,%s)")
    args = ((actor or {}).get("id"), (actor or {}).get("login", "system"), action, entity, entity_id, _dump(old), _dump(new))
    if cur is not None:
        cur.execute(sql, args)
    else:
        db.execute(sql, args)


def search(user=None, action=None, entity=None, date_from=None, date_to=None, text=None, page=1, size=50):
    where, p = ["1=1"], []
    if user:
        where.append("a.user_login LIKE %s"); p.append(f"%{user}%")
    if action:
        where.append("a.action = %s"); p.append(action)
    if entity:
        where.append("a.entity = %s"); p.append(entity)
    if date_from:
        where.append("a.created_at >= %s"); p.append(date_from)
    if date_to:
        where.append("a.created_at < DATE_ADD(%s, INTERVAL 1 DAY)"); p.append(date_to)
    if text:
        where.append("(a.old_data LIKE %s OR a.new_data LIKE %s)"); p += [f"%{text}%"] * 2
    w = " AND ".join(where)
    total = db.one(f"SELECT COUNT(*) n FROM audit_log a WHERE {w}", p)["n"]
    rows = db.query(
        f"SELECT a.id, a.created_at, a.user_login, a.action, a.entity, a.entity_id, a.old_data, a.new_data "
        f"FROM audit_log a WHERE {w} ORDER BY a.id DESC LIMIT %s OFFSET %s", p + [size, (page - 1) * size])
    return rows, total


def purge_older_than(days: int) -> int:
    with db.transaction() as cur:
        cur.execute("SET @nu_audit_purge = 1")          # единственный разрешённый путь удаления (иначе триггер запрещает)
        try:
            cur.execute("DELETE FROM audit_log WHERE created_at < DATE_SUB(NOW(), INTERVAL %s DAY)", (days,))
            return cur.rowcount
        finally:
            cur.execute("SET @nu_audit_purge = NULL")
