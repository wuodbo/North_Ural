import dbconnect as db

TYPES = ["booking", "tour", "review", "system", "import", "api"]


def ensure_settings(user_id: int):
    db.executemany(
        "INSERT IGNORE INTO notification_setting(user_id, type, popup, os_notify) VALUES (%s,%s,1,%s)",
        [(user_id, t, 1 if t in ("system", "api") else 0) for t in TYPES])


def send(user_id: int, type_: str, title: str, body: str = "", cur=None):
    sql = "INSERT INTO notification(user_id, type, title, body) VALUES (%s,%s,%s,%s)"
    args = (user_id, type_, title[:150], body[:500])
    if cur is not None:
        cur.execute(sql, args)
    else:
        db.execute(sql, args)


def send_to_roles(roles, type_, title, body="", cur=None, exclude_user=None):
    rows = db.query("SELECT id FROM app_user WHERE role IN %s AND deleted_at IS NULL AND is_blocked=0", (tuple(roles),))
    for r in rows:
        if r["id"] != exclude_user:
            send(r["id"], type_, title, body, cur)


def settings(user_id: int) -> dict:
    ensure_settings(user_id)
    return {r["type"]: {"popup": bool(r["popup"]), "os_notify": bool(r["os_notify"])}
            for r in db.query("SELECT type, popup, os_notify FROM notification_setting WHERE user_id=%s", (user_id,))}


def set_setting(user_id: int, type_: str, popup: bool, os_notify: bool):
    db.execute("REPLACE INTO notification_setting(user_id, type, popup, os_notify) VALUES (%s,%s,%s,%s)",
               (user_id, type_, int(popup), int(os_notify)))


def pending(user_id: int) -> list:
    st = settings(user_id)
    rows = db.query("SELECT id, type, title, body, created_at FROM notification "
                    "WHERE user_id=%s AND shown=0 ORDER BY id", (user_id,))
    if rows:
        db.execute("UPDATE notification SET shown=1 WHERE id IN %s", (tuple(r["id"] for r in rows),))
    for r in rows:
        r["popup"] = st[r["type"]]["popup"]
        r["os_notify"] = st[r["type"]]["os_notify"]
    return rows


def journal(user_id: int, type_=None, unread_only=False, page=1, size=50):
    where, p = ["user_id=%s"], [user_id]
    if type_:
        where.append("type=%s"); p.append(type_)
    if unread_only:
        where.append("is_read=0")
    w = " AND ".join(where)
    total = db.one(f"SELECT COUNT(*) n FROM notification WHERE {w}", p)["n"]
    rows = db.query(f"SELECT id, type, title, body, is_read, created_at FROM notification WHERE {w} "
                    f"ORDER BY id DESC LIMIT %s OFFSET %s", p + [size, (page - 1) * size])
    return rows, total


def mark_read(user_id: int, ids=None):
    if ids:
        db.execute("UPDATE notification SET is_read=1 WHERE user_id=%s AND id IN %s", (user_id, tuple(ids)))
    else:
        db.execute("UPDATE notification SET is_read=1 WHERE user_id=%s", (user_id,))


def unread_count(user_id: int) -> int:
    return db.one("SELECT COUNT(*) n FROM notification WHERE user_id=%s AND is_read=0", (user_id,))["n"]
