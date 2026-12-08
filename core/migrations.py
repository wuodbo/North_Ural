import re
from pathlib import Path

import config
import dbconnect as db
from core import logs

log = logs.get("migrations")
DIR = config.RESOURCE_DIR / "db" / "migrations"
BASELINE = 1            # версия, с которой считается «старая» БД без таблицы schema_migration


class MigrationError(Exception):
    pass


def discover():
    out = []
    for f in sorted(DIR.glob("[0-9][0-9][0-9]_*.sql")):
        text = f.read_text(encoding="utf-8")
        m = re.search(r"--\s*migrate:up\s*\n(.*?)--\s*migrate:down\s*\n(.*)$", text, re.S)
        if not m:
            raise MigrationError(f"{f.name}: нет блоков migrate:up / migrate:down")
        out.append((int(f.name[:3]), f.stem[4:], m.group(1), m.group(2)))
    return out


def split_statements(sql: str):
    delim, buf, out = ";", [], []
    for line in sql.splitlines():
        s = line.strip()
        if s.upper().startswith("DELIMITER "):
            delim = s.split(None, 1)[1]
            continue
        if not s or s.startswith("--"):
            continue
        buf.append(line)
        if s.endswith(delim):
            stmt = "\n".join(buf).rstrip()
            out.append(stmt[: -len(delim)].rstrip())
            buf = []
    if buf:
        out.append("\n".join(buf).strip())
    return [x for x in out if x]


def _ensure_table():
    db.execute("CREATE TABLE IF NOT EXISTS schema_migration (version INT PRIMARY KEY, name VARCHAR(100) NOT NULL, "
               "applied_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP) ENGINE=InnoDB COMMENT='Применённые миграции'")


def applied():
    _ensure_table()
    return {r["version"] for r in db.query("SELECT version FROM schema_migration")}


def current_version() -> int:
    a = applied()
    return max(a) if a else 0


def _run(sql):
    for stmt in split_statements(sql):
        db.execute(stmt)           # DDL в MySQL коммитится неявно — откат DDL невозможен, поэтому миграции небольшие


def apply_pending(target: int = None):
    _ensure_table()
    done = applied()
    if not done:
        legacy = db.one("SELECT COUNT(*) n FROM information_schema.tables WHERE table_schema=%s AND table_name='app_user'", (config.DB["database"],))["n"]
        if legacy:
            db.execute("INSERT INTO schema_migration(version, name) VALUES (%s, 'baseline')", (BASELINE,))
            done = {BASELINE}
    ran = []
    for ver, name, up, _ in discover():
        if ver in done or (target and ver > target):
            continue
        try:
            _run(up)
            db.execute("INSERT INTO schema_migration(version, name) VALUES (%s,%s)", (ver, name))
        except Exception as e:                      
            log.error("Миграция %03d %s не применена: %s", ver, name, e)
            raise MigrationError(f"{ver:03d}_{name}: {e}")
        log.info("Применена миграция %03d %s", ver, name)
        ran.append(ver)
    return ran


def rollback(steps: int = 1):
    files = {v: (n, d) for v, n, _, d in discover()}
    ran = []
    for ver in sorted(applied(), reverse=True)[:steps]:
        if ver not in files:
            raise MigrationError(f"Нет файла миграции {ver:03d}")
        name, down = files[ver]
        _run(down)
        db.execute("DELETE FROM schema_migration WHERE version=%s", (ver,))
        log.info("Откатана миграция %03d %s", ver, name)
        ran.append(ver)
    return ran


def status():
    done = applied()
    return [(v, n, v in done) for v, n, _, _ in discover()]
