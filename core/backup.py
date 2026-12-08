import base64
import gzip
import json
from datetime import datetime
from pathlib import Path

import config
import dbconnect as db
from core import audit, auth, logs, rbac

log = logs.get("backup")
DEFAULT_DIR = config.BASE_DIR / "backups"
EXCLUDE = {"user_session"}                  # сессии не копируем (после восстановления все входят заново)
FORMAT = 1
_B64 = "__b64__"                                 # маркер двоичных значений (фото) в JSON-копии


def _json_default(o):
    if isinstance(o, (bytes, bytearray)):
        return {_B64: base64.b64encode(bytes(o)).decode("ascii")}
    return str(o)


def _json_hook(d):
    return base64.b64decode(d[_B64]) if len(d) == 1 and _B64 in d else d


def settings():
    def get(k, d):
        r = db.one("SELECT value FROM app_setting WHERE `key`=%s", (k,))
        return r["value"] if r else d
    return {"dir": Path(get("backup_dir", str(DEFAULT_DIR))), "every_hours": int(get("backup_every_hours", "24")),
            "keep": int(get("backup_keep", "14"))}


def save_settings(user, directory, every_hours, keep):
    rbac.require(user["role"], "backup", "update")
    for k, v in (("backup_dir", str(directory)), ("backup_every_hours", str(int(every_hours))), ("backup_keep", str(max(1, int(keep))))):
        db.execute("REPLACE INTO app_setting(`key`, value, is_secret, updated_by) VALUES (%s,%s,0,%s)", (k, v, user["id"]))


def tables():
    rows = db.query("SELECT table_name AS t FROM information_schema.tables WHERE table_schema=%s AND table_type='BASE TABLE' ORDER BY table_name",
                    (config.DB["database"],))
    return [r["t"] for r in rows if r["t"] not in EXCLUDE]


def create_backup(user=None, directory=None, progress=None, tag="manual") -> Path:
    if user:
        rbac.require(user["role"], "backup", "create")
    directory = Path(directory or settings()["dir"])
    directory.mkdir(parents=True, exist_ok=True)
    names = tables()
    data, counts = {}, {}
    c = db.conn()
    cur = c.cursor()
    try:
        db.set_isolation(cur, "REPEATABLE READ")
        cur.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT")     # единый срез данных для всех таблиц
        for i, t in enumerate(names):
            cur.execute(f"SELECT * FROM `{t}`")
            data[t] = cur.fetchall()
            counts[t] = len(data[t])
            if progress:
                progress(int((i + 1) * 90 / len(names)))
        c.commit()
    finally:
        cur.close()
    meta = {"format": FORMAT, "app": "north_ural", "created": datetime.now().isoformat(timespec="seconds"), "tag": tag,
            "schema_version": _schema_version(), "counts": counts}
    path = directory / f"backup_{datetime.now():%Y%m%d_%H%M%S}.json.gz"
    with gzip.open(path, "wt", encoding="utf-8") as fh:
        json.dump({"meta": meta, "tables": data}, fh, ensure_ascii=False, default=_json_default)
    if progress:
        progress(100)
    audit.log(auth.actor(user) if user else {"id": None, "login": "scheduler"}, "admin", "backup", new={"file": path.name, "rows": sum(counts.values()), "tag": tag})
    log.info("Резервная копия %s: %s строк в %s таблицах", path.name, sum(counts.values()), len(counts))
    return path


def _schema_version():
    try:
        return db.one("SELECT COALESCE(MAX(version),0) v FROM schema_migration")["v"]
    except Exception:                               
        return 0


def read_backup(path):
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        doc = json.load(fh, object_hook=_json_hook)
    if doc.get("meta", {}).get("app") != "north_ural" or "tables" not in doc:
        raise ValueError("Это не резервная копия «Северного Урала»")
    return doc


def list_backups(directory=None):
    d = Path(directory or settings()["dir"])
    out = []
    for f in sorted(d.glob("backup_*.json.gz"), reverse=True) if d.exists() else []:
        st = f.stat()
        out.append({"path": f, "name": f.name, "size": st.st_size, "created": datetime.fromtimestamp(st.st_mtime)})
    return out


def verify_backup(path):
    try:
        doc = read_backup(path)
    except Exception as e:                       
        return False, f"Файл повреждён: {e}"
    for t, n in doc["meta"]["counts"].items():
        if len(doc["tables"].get(t, [])) != n:
            return False, f"Таблица {t}: ожидалось {n} строк"
    tmp = config.DB["database"] + "_verify"
    names = [t for t in doc["tables"] if doc["tables"][t] is not None]
    try:
        db.execute(f"DROP DATABASE IF EXISTS `{tmp}`")
        db.execute(f"CREATE DATABASE `{tmp}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
    except Exception as e:                             
        return True, f"Структура файла в порядке ({sum(doc['meta']['counts'].values())} строк). Пробное восстановление пропущено: {e}"
    try:
        c = db.conn()
        cur = c.cursor()
        cur.execute("SET FOREIGN_KEY_CHECKS=0")
        for t in names:
            cur.execute(f"CREATE TABLE `{tmp}`.`{t}` LIKE `{config.DB['database']}`.`{t}`")
            _insert(cur, f"`{tmp}`.`{t}`", doc["tables"][t])
        c.commit()
        for t in names:
            cur.execute(f"SELECT COUNT(*) n FROM `{tmp}`.`{t}`")
            if cur.fetchone()["n"] != len(doc["tables"][t]):
                return False, f"Таблица {t}: после загрузки число строк не совпало"
        cur.close()
        return True, f"Копия исправна: {len(names)} таблиц, {sum(doc['meta']['counts'].values())} строк успешно загружены во временную БД"
    except Exception as e:                            
        return False, f"Ошибка пробного восстановления: {e}"
    finally:
        db.execute(f"DROP DATABASE IF EXISTS `{tmp}`")


def _insert(cur, table, rows, chunk=500):
    if not rows:
        return
    cols = list(rows[0].keys())
    sql = f"INSERT INTO {table} ({', '.join(f'`{c}`' for c in cols)}) VALUES ({', '.join(['%s'] * len(cols))})"
    for i in range(0, len(rows), chunk):
        cur.executemany(sql, [tuple(r.get(c) for c in cols) for r in rows[i:i + chunk]])


def restore(user, path, progress=None):
    rbac.require(user["role"], "backup", "restore")
    doc = read_backup(path)
    names = [t for t in tables() if t in doc["tables"]]
    c = db.conn()
    cur = c.cursor()
    try:
        cur.execute("SET FOREIGN_KEY_CHECKS=0")
        cur.execute("SET @nu_audit_purge = 1")                     # аудит из копии заменяет текущий
        for i, t in enumerate(names):
            cur.execute(f"DELETE FROM `{t}`")
            _insert(cur, f"`{t}`", doc["tables"][t])
            if progress:
                progress(int((i + 1) * 100 / len(names)))
        cur.execute("SET @nu_audit_purge = NULL")
        cur.execute("SET FOREIGN_KEY_CHECKS=1")
        c.commit()
    except BaseException:
        c.rollback()
        try:
            cur.execute("SET FOREIGN_KEY_CHECKS=1")
            cur.execute("SET @nu_audit_purge = NULL")
        except Exception:                              
            pass
        raise
    finally:
        cur.close()
    db.execute("DELETE FROM user_session")                          # все входят заново
    audit.log({"id": None, "login": user["login"]}, "admin", "backup", new={"restored": Path(path).name})
    log.warning("Данные восстановлены из %s пользователем %s", Path(path).name, user["login"])
    return {t: len(doc["tables"][t]) for t in names}


def prune(directory=None, keep=None) -> int:
    keep = keep or settings()["keep"]
    old = list_backups(directory)[keep:]
    for b in old:
        b["path"].unlink(missing_ok=True)
    return len(old)


def due(directory=None, every_hours=None) -> bool:
    s = settings()
    every = s["every_hours"] if every_hours is None else every_hours
    if every <= 0:
        return False
    lst = list_backups(directory or s["dir"])
    return not lst or (datetime.now() - lst[0]["created"]).total_seconds() >= every * 3600


def run_scheduled():
    if not due():
        return None
    p = create_backup(None, tag="auto")
    prune()
    return p
