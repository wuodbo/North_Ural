import csv
import json
import os
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import pymysql

import config
import dbconnect as db
from core import audit, auth, i18n, logs, notify, rbac
from core.entities import ENTITIES
from core.repo import Repo, _coerce, lookup, validate, _map_db_error
from core.states import next_states

log = logs.get("io")


# экспорт
def build_rows(repo: Repo, columns, filters=None, sort=None, search=None, selected_ids=None, related=False):
    rows, _ = repo.list(filters=filters, sort=sort, search=search, page=1, size=None, only_ids=selected_ids)
    names = [c for c in columns]
    extra = list(repo.ent.related_sql) if related else []
    rel = repo.related([r["id"] for r in rows]) if related else {}
    heads = []
    for c in names:
        f = repo.ent.f(c)
        heads.append((c, i18n.label(f)))
    for e in extra:
        heads.append((e, e))
    out = []
    for r in rows:
        line = {}
        for c in names:
            f = repo.ent.f(c)
            line[c] = r.get(f.column)
        for e in extra:
            line[e] = rel.get(r["id"], {}).get(e)
        out.append(line)
    return heads, out


def _plain(v):
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, (datetime,)):
        return v.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(v, date):
        return v.isoformat()
    return v


def _text(repo_ent, key, v):
    if v is None:
        return ""
    try:
        f = repo_ent.f(key) if repo_ent else None
    except KeyError:
        f = None
    if f is not None:
        return i18n.fmt_cell(f, v)
    if isinstance(v, datetime):
        return i18n.fmt_datetime(v)
    if isinstance(v, date):
        return i18n.fmt_date(v)
    if isinstance(v, (float, Decimal)):
        return i18n.fmt_number(v)
    return str(v)


def export_file(path, fmt, heads, rows, ent=None, title="Export", delimiter=None, encoding=None, progress=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "json":
        data = [{h[1]: _plain(r.get(h[0])) for h in heads} for r in rows]
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    elif fmt == "csv":
        delim = {"tab": "\t"}.get(delimiter, delimiter) or (";" if i18n.language() == "ru" else ",")       # русский Excel ждёт «;»
        with open(path, "w", newline="", encoding=encoding or "utf-8-sig") as fh:
            w = csv.writer(fh, delimiter=delim)
            w.writerow([h[1] for h in heads])
            for i, r in enumerate(rows):
                w.writerow([_text(ent, h[0], r.get(h[0])) for h in heads])
                if progress and i % 200 == 0:
                    progress(int(i * 95 / max(len(rows), 1)))
    elif fmt == "xlsx":
        from openpyxl import Workbook
        from openpyxl.styles import Font
        wb = Workbook(); ws = wb.active; ws.title = title[:30]
        ws.append([h[1] for h in heads])
        for c in ws[1]:
            c.font = Font(bold=True)
        for i, r in enumerate(rows):
            ws.append([_plain(r.get(h[0])) if not isinstance(r.get(h[0]), (date, datetime)) else r.get(h[0]) for h in heads])
            if progress and i % 200 == 0:
                progress(int(i * 90 / max(len(rows), 1)))
        for i, h in enumerate(heads, 1):
            ws.column_dimensions[ws.cell(1, i).column_letter].width = min(max(len(str(h[1])) + 4, 12), 40)
            for cell in ws.iter_cols(min_col=i, max_col=i, min_row=2):
                for c in cell:
                    if isinstance(c.value, datetime):
                        c.number_format = "DD.MM.YYYY HH:MM" if i18n.language() == "ru" else "MM/DD/YYYY HH:MM"
                    elif isinstance(c.value, date):
                        c.number_format = "DD.MM.YYYY" if i18n.language() == "ru" else "MM/DD/YYYY"
        ws.freeze_panes = "A2"
        wb.save(path)
    elif fmt == "pdf":
        _pdf(path, heads, rows, ent, title)
    else:
        raise ValueError("Неизвестный формат")
    if progress:
        progress(100)
    return str(path)


def _pdf_font():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    for p in ("C:/Windows/Fonts/arial.ttf", "/Library/Fonts/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/dejavu/DejaVuSans.ttf"):
        if os.path.exists(p):
            pdfmetrics.registerFont(TTFont("NUFont", p))
            return "NUFont"
    return "Helvetica"      # без кириллицы — положите arial.ttf/DejaVuSans.ttf в систему


def _pdf(path, heads, rows, ent, title):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle
    font = _pdf_font()
    st = ParagraphStyle("c", fontName=font, fontSize=7.5, leading=9)
    hs = ParagraphStyle("h", fontName=font, fontSize=8, leading=10, textColor=colors.white)
    data = [[Paragraph(str(h[1]), hs) for h in heads]]
    for r in rows:
        data.append([Paragraph(_text(ent, h[0], r.get(h[0])).replace("&", "&amp;").replace("<", "&lt;"), st) for h in heads])
    doc = SimpleDocTemplate(str(path), pagesize=landscape(A4), leftMargin=20, rightMargin=20, topMargin=24, bottomMargin=24, title=title)
    t = Table(data, repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#235f37")),
                           ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
                           ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#eef5ee")]),
                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    head = Paragraph(f"{title} — {datetime.now().strftime('%d.%m.%Y %H:%M')}", ParagraphStyle("t", fontName=font, fontSize=11))
    doc.build([head, t])


def export_entity(user, entity_key, fmt, path, columns=None, filters=None, sort=None, search=None, selected_ids=None, related=False,
                  delimiter=None, encoding=None, progress=None):
    rbac.require((user or {}).get("role", "guest"), entity_key, "export")
    repo = Repo(entity_key, user)
    ent = repo.ent
    columns = columns or [f.name for f in ent.listed()]
    heads, rows = build_rows(repo, columns, filters, sort, search, selected_ids, related)
    if progress:
        progress(5)
    out = export_file(path, fmt, heads, rows, ent, i18n.tr("nav_" + entity_key) if ("nav_" + entity_key) in i18n.TEXT else ent.ru,
                      delimiter, encoding, progress)
    audit.log(auth.actor(user), "export", entity_key, new={"format": fmt, "rows": len(rows), "file": os.path.basename(out)})
    log.info("Экспорт %s: %s строк в %s", entity_key, len(rows), fmt)
    return out, len(rows)


# импорт
class ImportResult:
    def __init__(self):
        self.total = self.ok = 0
        self.errors = []            # [(номер_строки, {поле: (ключ, парам)} | текст)]
        self.rolled_back = False
        self.job_id = None

    @property
    def error_count(self):
        return len(self.errors)


def detect_encoding(path):
    raw = Path(path).read_bytes()
    try:
        raw.decode("utf-8-sig")
        return "utf-8-sig"
    except UnicodeDecodeError:
        return "cp1251"


def detect_delimiter(text):
    head = text.splitlines()[0] if text else ""
    return max(";,\t", key=head.count)


def read_file(path, encoding=None, delimiter=None):
    p = Path(path)
    ext = p.suffix.lower().lstrip(".")
    if ext == "json":
        data = json.loads(p.read_text(encoding="utf-8-sig"))
        if isinstance(data, dict):
            data = data.get("items") or data.get("data") or [data]
        return [dict(x) for x in data]
    if ext in ("xlsx", "xlsm"):
        from openpyxl import load_workbook
        ws = load_workbook(p, read_only=True, data_only=True).active
        it = ws.iter_rows(values_only=True)
        heads = [str(h).strip() if h is not None else "" for h in next(it)]
        return [dict(zip(heads, r)) for r in it if any(c not in (None, "") for c in r)]
    if ext == "csv":
        text = p.read_text(encoding=encoding or detect_encoding(p))
        delim = {"tab": "\t"}.get(delimiter, delimiter) or detect_delimiter(text)
        return [dict(r) for r in csv.DictReader(text.splitlines(), delimiter=delim)]
    raise ValueError("Поддерживаются CSV, XLSX, JSON")


def file_format(path):
    e = Path(path).suffix.lower().lstrip(".")
    return {"xlsm": "xlsx"}.get(e, e)


def _header_map(ent):
    m = {}
    for f in ent.fields:
        if f.importable and f.edit:
            for key in (f.name, f.ru, f.en, f.ru.lower(), f.en.lower()):
                m[key] = f
    return m


def suggest_mapping(ent, headers):
    hm = _header_map(ent)
    out = {}
    for h in headers:
        f = hm.get((h or "").strip()) or hm.get((h or "").strip().lower())
        out[h] = f.name if f else None
    return out


def _map_row(ent, raw, hm, lookups, mapping=None):
    out = {}
    fields = {f.name: f for f in ent.fields}
    for k, v in raw.items():
        if mapping is not None:
            name = mapping.get(k)
            f = fields.get(name) if name else None
        else:
            f = hm.get((k or "").strip()) or hm.get((k or "").strip().lower())
        if not f:
            continue
        if isinstance(v, str):
            v = v.strip()
        if f.kind == "fk" and v not in (None, ""):
            labels = lookups.setdefault(f.fk, {str(lb).lower(): i for i, lb in lookup(f.fk)})
            ids = {str(i) for i in labels.values()}
            v = int(v) if str(v) in ids and str(v).isdigit() and str(v).lower() not in labels else labels.get(str(v).lower(), v)
        out[f.name] = v
    return out


def run_import(user, entity_key, path, mode="all_or_nothing", progress=None, mapping=None, encoding=None, delimiter=None) -> ImportResult:

    rbac.require((user or {}).get("role", "guest"), entity_key, "import")
    ent = ENTITIES[entity_key]
    repo = Repo(entity_key, user)
    res = ImportResult()
    raw = read_file(path, encoding, delimiter)
    res.total = len(raw)
    job = db.execute("INSERT INTO import_job(user_id, entity, file_format, filename, status, total_rows) VALUES (%s,%s,%s,%s,'Новый',%s)",
                     (user["id"], entity_key, file_format(path), os.path.basename(str(path))[:255], res.total))
    res.job_id = job
    db.execute("UPDATE import_job SET status='В работе' WHERE id=%s", (job,))
    hm, lookups, rows = _header_map(ent), {}, []
    for n, r in enumerate(raw, start=2):                       # строка 1 — заголовок
        data = _map_row(ent, r, hm, lookups, mapping)
        errs = validate(ent, data, True)
        if errs:
            res.errors.append((n, errs))
        else:
            rows.append((n, data))
    if res.errors and mode == "all_or_nothing":
        res.rolled_back = True
        return _finish(user, ent, res, job, [])
    ok_rows = []
    if mode == "all_or_nothing" and ent.creator == "default" and rows:
        fast = _batch_insert(repo, rows, progress)          # пакетная вставка (быстро); при ошибке — ниже построчно, чтобы найти строку
        if fast is not None:
            ok_rows = fast
            if progress:
                progress(100)
            return _finish(user, ent, res, job, ok_rows)
    conn = db.conn()
    cur = conn.cursor()
    try:
        db.set_isolation(cur, "READ COMMITTED")
        for i, (n, data) in enumerate(rows):
            cur.execute("SAVEPOINT row_sp")
            try:
                repo_id = repo._create_tx(cur, data)
                ok_rows.append(repo_id)
                cur.execute("RELEASE SAVEPOINT row_sp")
            except pymysql.MySQLError as e:
                cur.execute("ROLLBACK TO SAVEPOINT row_sp")
                key = _map_db_error(e) or "err_db"
                if mode == "all_or_nothing":
                    res.errors.append((n, {"*": (key, {"e": str(e.args[-1])})}))
                    raise
                res.errors.append((n, {"*": (key, {"e": str(e.args[-1])})}))
            if progress and i % 20 == 0:
                progress(int((i + 1) * 100 / max(len(rows), 1)))
        conn.commit()
    except pymysql.MySQLError:
        conn.rollback()
        res.rolled_back = True
        ok_rows = []
    except BaseException:
        conn.rollback()
        raise
    finally:
        db.set_isolation(cur, None)
        cur.close()
    if progress:
        progress(100)
    return _finish(user, ent, res, job, ok_rows)


def _batch_insert(repo, rows, progress=None, chunk=500):
    groups = {}
    for n, data in rows:
        cols, vals = repo.insert_values(data)
        groups.setdefault(tuple(cols), []).append(vals)
    conn = db.conn()
    cur = conn.cursor()
    done = 0
    try:
        db.set_isolation(cur, "READ COMMITTED")
        for cols, batch in groups.items():
            sql = f"INSERT INTO `{repo.ent.table}` ({', '.join(f'`{c}`' for c in cols)}) VALUES ({', '.join(['%s'] * len(cols))})"
            for i in range(0, len(batch), chunk):
                cur.executemany(sql, batch[i:i + chunk])
                done += len(batch[i:i + chunk])
                if progress:
                    progress(int(done * 100 / len(rows)))
        conn.commit()
        return list(range(done))
    except pymysql.MySQLError:
        conn.rollback()
        return None
    finally:
        db.set_isolation(cur, None)
        cur.close()


def _finish(user, ent, res, job, ok_rows):
    res.ok = len(ok_rows)
    status = "Отменён" if res.rolled_back else "Завершён"
    summary = "; ".join(f"стр.{n}: {e}" for n, e in res.errors[:20])[:2000] or None
    db.execute("UPDATE import_job SET status=%s, ok_rows=%s, error_rows=%s, error_text=%s, finished_at=NOW() WHERE id=%s",
               (status, res.ok, min(res.error_count, res.total - res.ok), summary, job))
    audit.log(auth.actor(user), "import", ent.key, job, new={"ok": res.ok, "errors": res.error_count, "rolled_back": res.rolled_back})
    notify.send(user["id"], "import", "Импорт завершён" if not res.rolled_back else "Импорт отменён",
                f"{ent.ru}: принято {res.ok}, ошибок {res.error_count}")
    log.info("Импорт %s: ok=%s errors=%s rolled_back=%s", ent.key, res.ok, res.error_count, res.rolled_back)
    return res


# мастер импорта: предпросмотр, шаблоны, сохранённые сопоставления
def preview(entity_key, path, mapping=None, encoding=None, delimiter=None, limit=10):
    ent = ENTITIES[entity_key]
    raw = read_file(path, encoding, delimiter)
    heads = list(raw[0]) if raw else []
    if mapping is None:
        mapping = suggest_mapping(ent, heads)
    hm, lookups, out, bad = _header_map(ent), {}, [], 0
    for n, r in enumerate(raw, start=2):
        data = _map_row(ent, r, hm, lookups, mapping)
        errs = validate(ent, data, True)
        bad += bool(errs)
        if len(out) < limit:
            out.append((n, data, errs))
    return heads, out, len(raw), bad


def missing_required(ent, mapping):
    used = {v for v in mapping.values() if v}
    return [f for f in ent.editable(True) if f.required and f.importable and f.name not in used and f.name not in ("password",) or
            (f.name == "password" and f.required and f.name not in used and ent.creator in ("person", "user"))]


_EXAMPLE = {"text": "Пример", "email": "name@example.com", "phone": "+79991234567", "int": "5", "dec": "10.5", "date": "2027-07-01",
            "datetime": "2027-07-01 10:00:00", "bool": "0", "password": "Passw0rd#2026", "textarea": "Текст"}


def make_template(entity_key, path, fmt="csv"):
    ent = ENTITIES[entity_key]
    fields = [f for f in ent.fields if f.edit and f.importable]
    heads = [i18n.label(f) for f in fields]
    ex = []
    for f in fields:
        if f.kind == "enum":
            ex.append(f.enum[0])
        elif f.kind == "fk":
            ex.append("1")
        else:
            ex.append(_EXAMPLE.get(f.kind, "Пример"))
    rows = [dict(zip(range(len(heads)), ex))]
    export_file(path, fmt, list(zip(range(len(heads)), heads)), rows, None, ent.ru)
    return str(path)


def save_mapping(user_id, entity, name, mapping):
    db.execute("REPLACE INTO import_mapping(user_id, entity, name, mapping_json) VALUES (%s,%s,%s,%s)",
               (user_id, entity, name.strip()[:80], json.dumps(mapping, ensure_ascii=False)))


def load_mappings(user_id, entity):
    return [(r["id"], r["name"], json.loads(r["mapping_json"]) if isinstance(r["mapping_json"], str) else r["mapping_json"])
            for r in db.query("SELECT id, name, mapping_json FROM import_mapping WHERE user_id=%s AND entity=%s ORDER BY name", (user_id, entity))]


def delete_mapping(user_id, mapping_id):
    db.execute("DELETE FROM import_mapping WHERE id=%s AND user_id=%s", (mapping_id, user_id))
