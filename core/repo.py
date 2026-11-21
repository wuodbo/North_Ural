import re
from datetime import date, datetime

import pymysql

import dbconnect as db
from core import audit, auth, notify, rbac, security
from core.entities import ENTITIES, LOOKUPS, Entity

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_PHONE = re.compile(r"^\+?\d{10,15}$")
OPS = {"=", "!=", ">=", "<=", "like", "between", "in", "isnull"}


class ValidationError(Exception):
    def __init__(self, errors: dict):
        super().__init__(str(errors))
        self.errors = errors            # {поле: (ключ_i18n, параметры)}


class ConflictError(Exception):
    def __init__(self, key):
        super().__init__(key)
        self.key = key


def _map_db_error(e):
    code = e.args[0] if e.args else 0
    return {1062: "err_duplicate", 3819: "err_check", 4025: "err_check", 1451: "err_fk_restrict",
            1452: "err_fk_missing", 1644: "err_state"}.get(code)


def lookup(key: str):
    return [(r["id"], r["label"]) for r in db.query(LOOKUPS[key])]


# валидация
def validate(ent: Entity, data: dict, creating=True) -> dict:
    errs = {}
    for f in ent.editable(creating):
        v = data.get(f.name)
        empty = v is None or (isinstance(v, str) and not v.strip())
        if empty:
            if f.required and (creating or f.name in data):
                errs[f.name] = ("err_required", {})
            continue
        try:
            if f.kind in ("int", "fk"):
                n = int(v) if not isinstance(v, bool) else int(v)
                if f.min is not None and n < f.min or f.max is not None and n > f.max:
                    errs[f.name] = ("err_range", {"min": f.min, "max": f.max})
            elif f.kind == "dec":
                n = float(str(v).replace(",", "."))
                if f.min is not None and n < f.min or f.max is not None and n > f.max:
                    errs[f.name] = ("err_range", {"min": f.min, "max": f.max})
            elif f.kind == "date":
                _to_date(v)
            elif f.kind == "datetime":
                _to_datetime(v)
            elif f.kind == "enum":
                if str(v) not in f.enum:
                    errs[f.name] = ("err_enum", {"values": ", ".join(f.enum)})
            elif f.kind == "email":
                if not _EMAIL.match(str(v).strip()):
                    errs[f.name] = ("err_email", {})
            elif f.kind == "phone":
                if not _PHONE.match(str(v).strip()):
                    errs[f.name] = ("err_phone", {})
            elif f.kind == "password":
                pe = security.password_errors(str(v))
                if pe:
                    errs[f.name] = (pe[0], {})
        except (ValueError, TypeError):
            errs[f.name] = ("err_format", {"kind": f.kind})
            continue
        if f.maxlen and isinstance(v, str) and len(v.strip()) > f.maxlen:
            errs[f.name] = ("err_maxlen", {"n": f.maxlen})
    # межполевые правила
    if ent.key == "tour" and not errs.keys() & {"start_date", "end_date"}:
        if data.get("start_date") and data.get("end_date") and _to_date(data["end_date"]) < _to_date(data["start_date"]):
            errs["end_date"] = ("err_dates", {})
    return errs


def _to_date(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v).strip()
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    raise ValueError("date")


def _to_datetime(v):
    if isinstance(v, datetime):
        return v
    s = str(v).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%d.%m.%Y %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            pass
    raise ValueError("datetime")


def _coerce(f, v):
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    if f.kind in ("int", "fk"):
        return int(v)
    if f.kind == "dec":
        return float(str(v).replace(",", "."))
    if f.kind == "bool":
        return 1 if str(v).lower() in ("1", "true", "да", "yes") else 0
    if f.kind == "date":
        return _to_date(v)
    if f.kind == "datetime":
        return _to_datetime(v)
    return str(v).strip()


# репозиторий
class Repo:
    def __init__(self, entity_key: str, user: dict = None):
        self.ent: Entity = ENTITIES[entity_key]
        self.user = user                       # None = гость
        self.role = (user or {}).get("role", "guest")
        self.actor = auth.actor(user)

    # вспомогательное
    def _need(self, action):
        rbac.require(self.role, self.ent.key, action)

    def _expr(self, f):
        return f.expr or f"t.{f.name}"

    def _fexpr(self, f):
        return f.fexpr or (f.expr if f.expr and f.kind not in ("fk",) else f"t.{f.name}")

    def _select(self):
        cols = ["t.id"] + [f"{self._expr(f)} AS `{f.column}`" for f in self.ent.listed() if f.name != "id"]
        # FK-поля, которые есть в форме: нужен и сам id для фильтров/редактирования
        cols += [f"t.{f.name} AS `_{f.name}`" for f in self.ent.fields if f.kind == "fk" and f.table == "main"]
        return ", ".join(cols)

    def _where(self, filters, search, trash, scope=True):
        w, p = [], []
        if self.ent.soft:
            w.append("t.deleted_at IS NOT NULL" if trash else "t.deleted_at IS NULL")
        if scope and self.ent.scope:
            sql, params = self.ent.scope(self.user)
            w.append(sql); p += params
        for flt in filters or []:
            f = self.ent.f(flt["field"]); op = flt.get("op", "="); val = flt.get("value")
            if op not in OPS:
                raise ValueError("bad op")
            ex = self._fexpr(f)
            if op == "like":
                w.append(f"{ex} LIKE %s"); p.append(f"%{val}%")
            elif op == "between":
                lo, hi = val
                if lo not in (None, ""):
                    w.append(f"{ex} >= %s"); p.append(lo)
                if hi not in (None, ""):
                    w.append(f"{ex} <= %s"); p.append(hi)
            elif op == "in":
                w.append(f"{ex} IN %s"); p.append(tuple(val))
            elif op == "isnull":
                w.append(f"{ex} IS NULL" if val else f"{ex} IS NOT NULL")
            else:
                w.append(f"{ex} {op} %s"); p.append(val)
        if search:
            like = f"%{search.strip()}%"
            parts = [f"{e} LIKE %s" for e in self.ent.search]
            w.append("(" + " OR ".join(parts) + (" OR t.id = %s" if search.strip().isdigit() else "") + ")")
            p += [like] * len(parts)
            if search.strip().isdigit():
                p.append(int(search.strip()))
        return (" AND ".join(w) or "1=1"), p

    def _order(self, sort):
        parts = []
        for name, direction in (sort or [self.ent.default_sort]):
            try:
                f = self.ent.f(name)
            except KeyError:
                continue
            parts.append(f"`{f.column}` {'DESC' if str(direction).lower() == 'desc' else 'ASC'}")
        return ", ".join(parts + ["t.id DESC"])

    # чтение
    def list(self, filters=None, sort=None, page=1, size=25, search=None, trash=False, only_ids=None):
        self._need("read")
        if trash:
            self._need("restore")
        where, params = self._where(filters, search, trash)
        if only_ids:
            where += " AND t.id IN %s"; params.append(tuple(only_ids))
        base = f"FROM `{self.ent.table}` t {self.ent.joins} WHERE {where}"
        total = db.one(f"SELECT COUNT(*) n {base}", params)["n"]
        rows = db.query(f"SELECT {self._select()} {base} ORDER BY {self._order(sort)} LIMIT %s OFFSET %s",
                        params + [size, max(page - 1, 0) * size]) if size else db.query(
            f"SELECT {self._select()} {base} ORDER BY {self._order(sort)}", params)
        return rows, total

    def related(self, ids: list):
        if not ids or not self.ent.related_sql:
            return {}
        cols = ", ".join(f"{sql} AS `{name}`" for name, sql in self.ent.related_sql.items())
        rows = db.query(f"SELECT t.id, {cols} FROM `{self.ent.table}` t {self.ent.joins} WHERE t.id IN %s", (tuple(ids),))
        return {r["id"]: r for r in rows}

    def get(self, id_):
        self._need("read")
        where, params = self._where(None, None, False, scope=True)
        where = where.replace("t.deleted_at IS NULL", "1=1")
        row = db.one(f"SELECT t.* , {', '.join(self._expr(f) + ' AS `v_' + f.name + '`' for f in self.ent.fields if f.table == 'user' and f.kind != 'password')} "
                     f"FROM `{self.ent.table}` t {self.ent.joins} WHERE t.id=%s AND {where}".replace(" , FROM", " FROM"),
                     [id_] + params) if any(f.table == "user" for f in self.ent.fields) else db.one(
            f"SELECT t.* FROM `{self.ent.table}` t {self.ent.joins} WHERE t.id=%s AND {where}", [id_] + params)
        if not row:
            return None
        out = {}
        for f in self.ent.fields:
            if f.table == "user":
                out[f.name] = row.get("v_" + f.name)
            elif f.name in row:
                out[f.name] = row[f.name]
        out["id"] = row["id"]
        return out

    # запись
    def _guide_lock(self, data, creating):
        if self.ent.key != "tour" or self.role != "guide":
            return
        me = db.one("SELECT id FROM guide WHERE user_id=%s AND deleted_at IS NULL", (self.user["id"],))
        if not me:
            raise rbac.PermissionDenied("Нет профиля гида")
        if data.get("guide_id") not in (None, "") and int(data["guide_id"]) != me["id"]:
            raise rbac.PermissionDenied("Гид может создавать и менять туры только на себя")
        if creating:
            data["guide_id"] = me["id"]

    def create(self, data: dict) -> int:
        self._need("create")
        self._guide_lock(data, True)
        errs = validate(self.ent, data, True)
        if errs:
            raise ValidationError(errs)
        try:
            with db.transaction() as cur:
                new_id = self._create_tx(cur, data)
                audit.log(self.actor, "create", self.ent.key, new_id, None, self._public(data), cur)
                if self.ent.key == "tour" and self.role == "guide":          # администратор видит новые туры гидов
                    notify.send_to_roles(["admin"], "tour", "Новый тур гида", str(data.get("name", ""))[:100], cur)
            return new_id
        except pymysql.MySQLError as e:
            key = _map_db_error(e)
            if key:
                raise ConflictError(key)
            raise

    def _public(self, data):
        return {k: v for k, v in data.items() if k != "password"}

    def _create_tx(self, cur, data):
        ent = self.ent
        if ent.creator in ("person", "user"):
            uf = [f for f in ent.fields if (f.table == "user" or ent.creator == "user") and f.edit]
            vals = {f.name: _coerce(f, data.get(f.name)) for f in uf if f.name != "password"}
            role = vals.pop("role", None) or ("guide" if ent.key == "guide" else "tourist")
            cur.execute(
                "INSERT INTO app_user(login,password_hash,role,first_name,last_name,email,phone) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (vals["login"], security.hash_password(data["password"]), role, vals["first_name"], vals["last_name"],
                 vals["email"], vals.get("phone")))
            uid = cur.lastrowid
            if ent.creator == "user":
                return uid
            main = {f.name: _coerce(f, data.get(f.name)) for f in ent.fields if f.edit and f.table == "main" and f.name in data}
            cols = ["user_id"] + list(main)
            cur.execute(f"INSERT INTO `{ent.table}` ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))})",
                        [uid] + list(main.values()))
            return cur.lastrowid
        cols, vals = self.insert_values(data)
        cur.execute(f"INSERT INTO `{ent.table}` ({', '.join(f'`{c}`' for c in cols)}) VALUES ({', '.join(['%s'] * len(cols))})", vals)
        return cur.lastrowid

    def insert_values(self, data):
        ent = self.ent
        vals = {f.name: _coerce(f, data.get(f.name)) for f in ent.editable(True) if f.name in data}
        if ent.key in ("tour", "booking"):
            vals["created_by"] = (self.user or {}).get("id")
        if ent.key == "review":
            vals.setdefault("review_date", date.today())
        return list(vals), list(vals.values())

    def update(self, id_: int, data: dict):
        self._need("update")
        self._guide_lock(data, False)
        old = self.get(id_)
        if not old:
            raise ConflictError("err_not_found")
        errs = validate(self.ent, {**old, **data}, False)
        errs = {k: v for k, v in errs.items() if k in data or k in ("end_date",)}
        if errs:
            raise ValidationError(errs)
        try:
            with db.transaction() as cur:
                changed_old, changed_new = {}, {}
                for table, alias in (("main", self.ent.table), ("user", "app_user")):
                    fs = [f for f in self.ent.editable(False) if f.name in data and (f.table == table or self.ent.creator == "user" and table == "main")]
                    if not fs:
                        continue
                    sets = ", ".join(f"`{f.name}`=%s" for f in fs)
                    vals = [_coerce(f, data[f.name]) for f in fs]
                    if table == "main":
                        cur.execute(f"UPDATE `{self.ent.table}` SET {sets} WHERE id=%s", vals + [id_])
                    else:
                        cur.execute(f"UPDATE app_user SET {sets} WHERE id=(SELECT user_id FROM `{self.ent.table}` WHERE id=%s)", vals + [id_])
                    for f, v in zip(fs, vals):
                        if str(old.get(f.name)) != str(v):
                            changed_old[f.name], changed_new[f.name] = old.get(f.name), v
                audit.log(self.actor, "update", self.ent.key, id_, changed_old, changed_new, cur)
        except pymysql.MySQLError as e:
            key = _map_db_error(e)
            if key:
                raise ConflictError(key)
            raise

    def soft_delete(self, id_: int):
        self._need("delete")
        self._flag(id_, deleting=True)

    def restore(self, id_: int):
        self._need("restore")
        self._flag(id_, deleting=False)

    def _flag(self, id_, deleting):
        where, params = self._where(None, None, trash=not deleting)
        with db.transaction() as cur:
            cur.execute(f"UPDATE `{self.ent.table}` t {self.ent.joins} SET t.deleted_at={'NOW()' if deleting else 'NULL'} "
                        f"WHERE t.id=%s AND {where}", [id_] + params)
            if cur.rowcount == 0:
                raise ConflictError("err_not_found")
            audit.log(self.actor, "delete" if deleting else "restore", self.ent.key, id_, cur=cur)

    def purge(self, id_: int):
        self._need("purge")
        try:
            with db.transaction() as cur:
                cur.execute(f"DELETE FROM `{self.ent.table}` WHERE id=%s AND deleted_at IS NOT NULL", (id_,))
                if cur.rowcount == 0:
                    raise ConflictError("err_not_found")
                audit.log(self.actor, "purge", self.ent.key, id_, cur=cur)
        except pymysql.MySQLError as e:
            key = _map_db_error(e)
            if key:
                raise ConflictError(key)
            raise

    def set_published(self, id_: int, flag: bool):
        self._need("publish")
        if not self.ent.has_publish:
            raise ValueError("Сущность не публикуется")
        try:
            with db.transaction() as cur:
                cur.execute(f"UPDATE `{self.ent.table}` SET is_published=%s WHERE id=%s AND deleted_at IS NULL", (int(flag), id_))
                if cur.rowcount == 0:
                    raise ConflictError("err_not_found")
                audit.log(self.actor, "publish", self.ent.key, id_, new={"is_published": int(flag)}, cur=cur)
        except pymysql.MySQLError as e:
            key = _map_db_error(e)
            if key:
                raise ConflictError(key)
            raise


# связи M:N
def tour_equipment(tour_id):
    return db.query("SELECT te.equipment_id, e.name, te.quantity FROM tour_equipment te JOIN equipment e ON e.id=te.equipment_id "
                    "WHERE te.tour_id=%s ORDER BY e.name", (tour_id,))


def set_tour_equipment(user, tour_id, items):
    rbac.require((user or {}).get("role"), "tour", "update")
    with db.transaction() as cur:
        cur.execute("DELETE FROM tour_equipment WHERE tour_id=%s", (tour_id,))
        for eid, qty in items:
            cur.execute("INSERT INTO tour_equipment(tour_id, equipment_id, quantity) VALUES (%s,%s,%s)", (tour_id, eid, qty))
        audit.log(auth.actor(user), "update", "tour_equipment", tour_id, new={"items": len(items)}, cur=cur)


def route_rivers(route_id):
    return [r["river_id"] for r in db.query("SELECT river_id FROM route_river WHERE route_id=%s", (route_id,))]


def set_route_rivers(user, route_id, river_ids):
    rbac.require((user or {}).get("role"), "route", "update")
    with db.transaction() as cur:
        cur.execute("DELETE FROM route_river WHERE route_id=%s", (route_id,))
        for rid in river_ids:
            cur.execute("INSERT INTO route_river(route_id, river_id) VALUES (%s,%s)", (route_id, rid))
        audit.log(auth.actor(user), "update", "route_river", route_id, new={"rivers": list(river_ids)}, cur=cur)


# сохранённые фильтры
def saved_filters(user_id, entity):
    import json
    return [(r["id"], r["name"], json.loads(r["filter_json"]) if isinstance(r["filter_json"], str) else r["filter_json"])
            for r in db.query("SELECT id, name, filter_json FROM saved_filter WHERE user_id=%s AND entity=%s ORDER BY name", (user_id, entity))]


def save_filter(user_id, entity, name, payload):
    import json
    db.execute("REPLACE INTO saved_filter(user_id, entity, name, filter_json) VALUES (%s,%s,%s,%s)",
               (user_id, entity, name.strip()[:80], json.dumps(payload, ensure_ascii=False, default=str)))


def delete_filter(user_id, filter_id):
    db.execute("DELETE FROM saved_filter WHERE id=%s AND user_id=%s", (filter_id, user_id))
