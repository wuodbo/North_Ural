import threading
from contextlib import contextmanager

import pymysql
from pymysql.cursors import DictCursor

import config

_local = threading.local()

def get_db_connection():
    return pymysql.connect(
        charset="utf8mb4", cursorclass=DictCursor, autocommit=False, **config.DB
    )

def conn():
    c = getattr(_local, "conn", None)
    if c is None or not c.open:
        c = get_db_connection()
        _local.conn = c
    else:
        try:
            c.ping(reconnect=False)
        except pymysql.MySQLError:
            c = get_db_connection()
            _local.conn = c
    return c

def close():
    c = getattr(_local, "conn", None)
    if c is not None and c.open:
        c.close()
    _local.conn = None

ISOLATION = {"READ COMMITTED", "REPEATABLE READ", "SERIALIZABLE"}

@contextmanager
def transaction(isolation=None):
    c = conn()
    cur = c.cursor()
    try:
        set_isolation(cur, isolation)
        yield cur
        c.commit()
    except BaseException:
        c.rollback()
        raise
    finally:
        set_isolation(cur, None)           
        cur.close()

def set_isolation(cur, level):
    level = level or "REPEATABLE READ"
    if level not in ISOLATION:
        raise ValueError("Неизвестный уровень изоляции")
    cur.execute(f"SET SESSION TRANSACTION ISOLATION LEVEL {level}")

def query(sql, params=None):
    c = conn()
    with c.cursor() as cur:
        cur.execute(sql, params if params else None)
        rows = cur.fetchall()
    c.commit()          
    return list(rows)

def one(sql, params=None):
    rows = query(sql, params)
    return rows[0] if rows else None

def execute(sql, params=None):
    with transaction() as cur:
        cur.execute(sql, params if params else None)
        return cur.lastrowid

def executemany(sql, seq, chunk=500):
    seq = list(seq)
    with transaction() as cur:
        for i in range(0, len(seq), chunk):
            cur.executemany(sql, seq[i:i + chunk])
    return len(seq)

def explain(sql, params=None):
    return query("EXPLAIN " + sql, params)
