import json
from datetime import datetime, timedelta

import dbconnect as db
from core import logs

log = logs.get("cache")


def put(source_id: int, key: str, payload, ttl: int, status="ok", http_status=200):
    text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
    now = datetime.now().replace(microsecond=0)
    db.execute(
        "INSERT INTO api_cache(source_id, cache_key, payload, status, http_status, size_bytes, ttl_seconds, fetched_at, expires_at) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) ON DUPLICATE KEY UPDATE payload=VALUES(payload), status=VALUES(status), "
        "http_status=VALUES(http_status), size_bytes=VALUES(size_bytes), ttl_seconds=VALUES(ttl_seconds), "
        "fetched_at=VALUES(fetched_at), expires_at=VALUES(expires_at)",
        (source_id, key[:200], text, status, http_status, len(text.encode()), ttl, now, now + timedelta(seconds=ttl)))


def get(source_id: int, key: str, allow_stale=False):
    r = db.one("SELECT payload, status, fetched_at, expires_at, ttl_seconds FROM api_cache WHERE source_id=%s AND cache_key=%s",
               (source_id, key[:200]))
    if not r:
        return None
    fresh = r["expires_at"] > datetime.now() and r["status"] == "ok"
    if not fresh and not allow_stale:
        return None
    try:
        data = json.loads(r["payload"])
    except ValueError:
        data = r["payload"]
    return {"data": data, "fresh": fresh, "fetched_at": r["fetched_at"], "expires_at": r["expires_at"]}


def mark_stale():
    with db.transaction() as cur:
        cur.execute("UPDATE api_cache SET status='stale' WHERE expires_at < NOW() AND status='ok'")
        return cur.rowcount


def cleanup(retention_hours: int = 24) -> int:
    mark_stale()
    with db.transaction() as cur:
        cur.execute("DELETE FROM api_cache WHERE expires_at < DATE_SUB(NOW(), INTERVAL %s HOUR)", (retention_hours,))
        n = cur.rowcount
    if n:
        log.info("Кеш: удалено устаревших записей: %s", n)
    return n


def stats():
    total = db.one("SELECT COUNT(*) n, COALESCE(SUM(size_bytes),0) s, COALESCE(SUM(expires_at < NOW()),0) expired FROM api_cache")
    per = db.query("SELECT s.id, s.code, s.title, COUNT(c.id) n, COALESCE(SUM(c.size_bytes),0) size, "
                   "COALESCE(AVG(c.ttl_seconds),s.cache_ttl_s) ttl, MAX(c.fetched_at) last_fetch, "
                   "COALESCE(SUM(c.expires_at < NOW()),0) expired "
                   "FROM api_source s LEFT JOIN api_cache c ON c.source_id=s.id GROUP BY s.id ORDER BY s.id")
    return {"entries": int(total["n"]), "bytes": int(total["s"]), "expired": int(total["expired"]), "sources": per}


def entries(source_id=None, limit=500):
    w, p = ("WHERE c.source_id=%s", [source_id]) if source_id else ("", [])
    return db.query(f"SELECT c.id, s.code, c.cache_key, c.status, c.http_status, c.size_bytes, c.ttl_seconds, c.fetched_at, c.expires_at "
                    f"FROM api_cache c JOIN api_source s ON s.id=c.source_id {w} ORDER BY c.fetched_at DESC LIMIT %s", p + [limit])


def clear(source_id=None, expired_only=False, key_like=None) -> int:
    where, p = [], []
    if source_id:
        where.append("source_id=%s"); p.append(source_id)
    if expired_only:
        where.append("expires_at < NOW()")
    if key_like:
        where.append("cache_key LIKE %s"); p.append(key_like)
    with db.transaction() as cur:
        cur.execute("DELETE FROM api_cache" + (" WHERE " + " AND ".join(where) if where else ""), p)
        return cur.rowcount
