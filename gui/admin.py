import json

from PySide6.QtCore import QTimer, QUrl, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDateEdit, QFileDialog, QFormLayout, QFrame, QGridLayout, QHBoxLayout,
                               QHeaderView, QInputDialog, QLabel, QLineEdit, QPlainTextEdit, QSpinBox, QTableWidget, QTableWidgetItem,
                               QProgressDialog, QTabWidget, QVBoxLayout, QWidget)

import config
import dbconnect as db
from core import api_clients, audit, auth, backup, cache, i18n, importexport, logs, migrations, rbac, stats, usermgmt
from gui import tasks
from gui.entity_page import EntityPage
from gui.forms import err_text
from gui.widgets import BarChart, button, confirm, hint_label, show_error, show_info, title_label

tr = i18n.tr
ru = lambda: i18n.language() == "ru"   


def L(a, b):
    return a if ru() else b


class SimpleTable(QTableWidget):
    def __init__(self, heads, widths=()):
        super().__init__(0, len(heads))
        self.setHorizontalHeaderLabels(heads)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setAlternatingRowColors(True); self.verticalHeader().hide()
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive); self.horizontalHeader().setStretchLastSection(True)
        for i, w in enumerate(widths):
            self.setColumnWidth(i, w)

    def fill(self, rows, ids=None):
        self.setRowCount(len(rows))
        for i, r in enumerate(rows):
            for c, v in enumerate(r):
                it = QTableWidgetItem("" if v is None else str(v))
                if c == 0 and ids:
                    it.setData(Qt.ItemDataRole.UserRole, ids[i])
                self.setItem(i, c, it)

    def sel_id(self):
        r = self.currentRow()
        return self.item(r, 0).data(Qt.ItemDataRole.UserRole) if r >= 0 else None


# пользователи
def users_tab(ctx):
    p = EntityPage("user", ctx)
    me = ctx.user

    def sel():
        ids = p.selected_ids()
        return ids[0] if len(ids) == 1 else None

    def act(fn, ok):
        uid = sel()
        if not uid:
            return
        try:
            res = fn(uid); p.reload(); ctx.toast(ok, "", "ok"); return res
        except Exception as e:                          
            show_error(p, str(e))

    def set_role():
        uid = sel()
        if not uid:
            return
        roles = ["tourist", "guide", "admin"]
        r, ok = QInputDialog.getItem(p, tr("set_role"), tr("role"), [i18n.tr_value(x) for x in roles], 0, False)
        if ok:
            act(lambda u: usermgmt.set_role(me, u, roles[[i18n.tr_value(x) for x in roles].index(r)]), tr("set_role"))

    def block(flag):
        act(lambda u: usermgmt.set_blocked(me, u, flag), tr("block") if flag else tr("unblock"))

    def reset_pwd():
        uid = sel()
        if uid and confirm(p, tr("reset_pwd") + "?"):
            tmp = act(lambda u: usermgmt.reset_password(me, u), tr("reset_pwd"))
            if tmp:
                show_info(p, tr("temp_password") + f"\n\n{tmp}")

    def reset_2fa():
        if sel() and confirm(p, tr("reset_2fa") + "?"):
            act(lambda u: usermgmt.reset_2fa(me, u), tr("reset_2fa"))

    def end_sessions():
        if sel():
            act(lambda u: auth.revoke_all(u, auth.actor(me)), tr("end_sessions"))

    for text, fn, name in ((tr("set_role"), set_role, None), (tr("block"), lambda: block(True), "danger"), (tr("unblock"), lambda: block(False), None),
                           (tr("reset_pwd"), reset_pwd, None), (tr("reset_2fa"), reset_2fa, None), (tr("end_sessions"), end_sessions, None)):
        b = button(text, fn, name)
        b.refresh_state = lambda b=b: b.setEnabled(sel() is not None)
        b.setEnabled(False)
        p.actions.insertWidget(p.actions.count() - 1, b); p.extra_buttons.append(b)
    return p


# внешние API
class ApiTab(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx, self.cur = ctx, None
        lay = QHBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0)
        left = QVBoxLayout()
        self.table = SimpleTable([L("Источник", "Source"), L("Включён", "Enabled"), L("Синхр.", "Synced"), L("Статус", "Status")], (190, 80, 150))
        self.table.itemSelectionChanged.connect(self.pick)
        left.addWidget(self.table, 1)
        self.log = SimpleTable([L("Время", "Time"), "URL", "HTTP", "ms", L("Ошибка", "Error")], (130, 280, 50, 60))
        left.addWidget(QLabel(L("Журнал запросов", "Request log"))); left.addWidget(self.log, 1)
        lay.addLayout(left, 1)
        side = QFrame(); side.setObjectName("glass"); form = QFormLayout(side)
        self.f = {}
        self.f["base_url"] = QLineEdit(); self.f["auth_type"] = QComboBox(); self.f["auth_type"].addItems(["none", "api_key", "oauth2"])
        self.f["api_key_param"] = QLineEdit(); self.f["oauth_token_url"] = QLineEdit(); self.f["client_id"] = QLineEdit()
        self.secret = QLineEdit(); self.secret.setEchoMode(QLineEdit.EchoMode.Password)
        self.secret.setPlaceholderText(L("пусто — не менять (хранится зашифрованно)", "empty — keep (stored encrypted)"))
        for k, a, b_, d in (("timeout_s", 1, 120, 10), ("max_retries", 0, 10, 2), ("rate_limit_per_min", 1, 10000, 60), ("cache_ttl_s", 1, 10**7, 3600), ("sync_every_min", 0, 10**5, 0)):
            s = QSpinBox(); s.setRange(a, b_); s.setValue(d); self.f[k] = s
        self.f["enabled"] = QCheckBox()
        labels = {"base_url": "URL", "auth_type": L("Авторизация", "Auth"), "api_key_param": L("Параметр ключа", "Key parameter"),
                  "oauth_token_url": "OAuth token URL", "client_id": "Client ID", "timeout_s": L("Таймаут, с", "Timeout, s"),
                  "max_retries": L("Повторов", "Retries"), "rate_limit_per_min": L("Лимит, запр./мин", "Limit, req/min"),
                  "cache_ttl_s": L("TTL кеша, с", "Cache TTL, s"), "sync_every_min": L("Авто-синхр., мин (0 — нет)", "Auto-sync, min (0 = off)"),
                  "enabled": L("Включён", "Enabled")}
        for k, w in self.f.items():
            form.addRow(labels[k], w)
            if k == "client_id":
                form.addRow(L("Секрет / ключ", "Secret / key"), self.secret)
        row = QHBoxLayout()
        row.addWidget(button(tr("save"), self.save, "primary")); row.addWidget(button(tr("test_conn"), self.test))
        form.addRow(row)
        form.addRow(button(tr("sync_now") + "  (Ctrl+Shift+R)", ctx.sync_now))
        self.info = hint_label(""); form.addRow(self.info)
        side.setFixedWidth(360)
        lay.addWidget(side)
        self.reload()

    def reload(self):
        self.sources = api_clients.list_sources()
        self.table.fill([[s["title"], tr("yes") if s["enabled"] else tr("no"), i18n.fmt_datetime(s["last_sync_at"]), s["last_status"] or "—"] for s in self.sources],
                        [s["id"] for s in self.sources])
        logs_ = db.query("SELECT created_at, url, status_code, duration_ms, error FROM api_request_log ORDER BY id DESC LIMIT 100")
        self.log.fill([[i18n.fmt_datetime(r["created_at"]), r["url"], r["status_code"], r["duration_ms"], r["error"]] for r in logs_])
        if self.cur is None and self.sources:
            self.table.selectRow(0)

    def pick(self):
        sid = self.table.sel_id()
        s = next((x for x in self.sources if x["id"] == sid), None)
        if not s:
            return
        self.cur = s
        for k, w in self.f.items():
            v = s[k]
            if isinstance(w, QLineEdit):
                w.setText(v or "")
            elif isinstance(w, QComboBox):
                w.setCurrentText(v)
            elif isinstance(w, QSpinBox):
                w.setValue(int(v))
            else:
                w.setChecked(bool(v))
        self.secret.clear()
        self.info.setText(L("Ключ задан", "Key is set") if s["secret_enc"] else L("Ключ не задан", "No key set"))

    def values(self):
        out = {}
        for k, w in self.f.items():
            out[k] = (w.text().strip() or None) if isinstance(w, QLineEdit) else w.currentText() if isinstance(w, QComboBox) else w.value() if isinstance(w, QSpinBox) else int(w.isChecked())
        out["base_url"] = out["base_url"] or ""
        out["api_key_param"] = out["api_key_param"] or "key"
        return out

    def save(self):
        if not self.cur:
            return
        v = self.values()
        if not v["base_url"].startswith(("http://", "https://")):
            return show_error(self, L("URL должен начинаться с http:// или https://", "URL must start with http:// or https://"))
        try:
            api_clients.save_source(self.ctx.user, self.cur["id"], secret=self.secret.text() or None, **v)
        except Exception as e:                           
            return show_error(self, str(e))
        self.ctx.toast(tr("save"), self.cur["title"], "ok"); self.reload()

    def test(self):
        if not self.cur:
            return
        self.save()
        c = api_clients.client(self.cur["code"])
        tasks.run_async(c.test, on_done=lambda r: self.ctx.toast(tr("test_conn"), f"{r[1]} · {r[2]} ms", "ok" if r[0] else "error"),
                        on_fail=lambda m: self.ctx.toast(tr("test_conn"), m, "error"))


# кеш
class CacheTab(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0)
        self.summary = QLabel(); lay.addWidget(self.summary)
        self.per = SimpleTable([L("Источник", "Source"), L("Записей", "Entries"), L("Размер", "Size"), L("Средний TTL, с", "Avg TTL, s"), L("Устарело", "Expired"), L("Обновлено", "Fetched")], (200, 80, 100, 120, 90))
        self.per.setMaximumHeight(150); lay.addWidget(self.per)
        self.table = SimpleTable(["id", L("Источник", "Source"), L("Ключ", "Key"), L("Статус", "Status"), "HTTP", L("Размер", "Size"), "TTL", L("Получено", "Fetched"), L("Истекает", "Expires")],
                                 (50, 100, 260, 70, 60, 80, 70, 130))
        lay.addWidget(self.table, 1)
        row = QHBoxLayout()
        row.addWidget(button(tr("clear_expired"), lambda: self.clear(expired_only=True)))
        row.addWidget(button(L("Очистить выбранный источник", "Clear selected source"), self.clear_source))
        row.addWidget(button(tr("clear_all"), lambda: self.clear(), "danger"))
        row.addWidget(button(L("Обновить из API", "Refresh from API") + "  (Ctrl+Shift+R)", ctx.sync_now, "primary"))
        row.addStretch()
        row.addWidget(QLabel(L("Автоочистка каждые, мин:", "Auto-clean every, min:")))
        self.every = QSpinBox(); self.every.setRange(1, 1440)
        r = db.one("SELECT value FROM app_setting WHERE `key`='cache_cleanup_min'")
        self.every.setValue(int(r["value"]) if r else 30)
        self.every.editingFinished.connect(self.save_every)
        row.addWidget(self.every)
        lay.addLayout(row)
        self.reload()

    def reload(self):
        s = cache.stats()
        self.summary.setText(f"{L('Записей', 'Entries')}: {s['entries']}   ·   {L('Размер', 'Size')}: {s['bytes'] / 1024:.1f} KB   ·   {L('Устарело', 'Expired')}: {s['expired']}")
        self.per.fill([[x["title"], x["n"], f"{int(x['size'])} B", int(x["ttl"]), int(x["expired"]), i18n.fmt_datetime(x["last_fetch"])] for x in s["sources"]], [x["id"] for x in s["sources"]])
        e = cache.entries()
        self.table.fill([[r["id"], r["code"], r["cache_key"], r["status"], r["http_status"], f"{r['size_bytes']} B", r["ttl_seconds"],
                          i18n.fmt_datetime(r["fetched_at"]), i18n.fmt_datetime(r["expires_at"])] for r in e])

    def clear(self, **kw):
        if kw.get("expired_only") or confirm(self, tr("clear_all") + "?"):
            n = cache.clear(**kw)
            self.ctx.toast(tr("clear_expired"), f"{n}", "ok"); self.reload()

    def clear_source(self):
        sid = self.per.sel_id()
        if sid:
            self.ctx.toast(tr("clear_all"), f"{cache.clear(source_id=sid)}", "ok"); self.reload()

    def save_every(self):
        db.execute("REPLACE INTO app_setting(`key`, value, is_secret, updated_by) VALUES ('cache_cleanup_min', %s, 0, %s)", (str(self.every.value()), self.ctx.user["id"]))
        self.ctx.apply_schedule()


# статистика
class StatsTab(QWidget):
    def __init__(self, ctx):
        super().__init__()
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0)
        top = QHBoxLayout(); top.addStretch(); top.addWidget(button(tr("refresh"), self.reload)); lay.addLayout(top)
        g = QGridLayout()
        self.c = {k: BarChart(t, col) for k, t, col in (
            ("counts", L("Количество записей", "Record counts"), "#bfe6b0"), ("imports", L("Импорты по дням", "Imports per day"), "#a8d8ea"),
            ("api", L("Ошибки API по дням", "API errors per day"), "#f4a99b"), ("users", L("Пользователи по ролям", "Users by role"), "#e9d58f"),
            ("bookings", L("Бронирования по состояниям", "Bookings by state"), "#c9b6e8"), ("logins", L("Неудачные входы по дням", "Failed logins per day"), "#f0b27a"))}
        for i, w in enumerate(self.c.values()):
            f = QFrame(); f.setObjectName("glass"); v = QVBoxLayout(f); v.addWidget(w); g.addWidget(f, i // 2, i % 2)
        lay.addLayout(g, 1)
        self.timer = QTimer(self, interval=30000); self.timer.timeout.connect(self.reload); self.timer.start()   # автообновление
        self.reload()

    def reload(self):
        names = {"tour": L("Туры", "Tours"), "booking": L("Брон.", "Bookings"), "review": L("Отзывы", "Reviews"), "route": L("Маршр.", "Routes"),
                 "equipment": L("Снаряж.", "Equip."), "guide": L("Гиды", "Guides"), "tourist": L("Туристы", "Tourists"), "app_user": L("Польз.", "Users")}
        self.c["counts"].set_data([(names[k], v) for k, v in stats.counts().items()])
        d = lambda x: x.strftime("%d.%m") if hasattr(x, "strftime") else str(x)   
        self.c["imports"].set_data([(d(r["d"]), r["n"]) for r in stats.imports_by_day()])
        self.c["api"].set_data([(d(r["d"]), int(r["errors"] or 0)) for r in stats.api_errors_by_day()])
        self.c["users"].set_data([(i18n.tr_value(r["role"]), r["n"]) for r in stats.users_by_role()])
        self.c["bookings"].set_data([(i18n.tr_value(r["status"]), r["n"]) for r in stats.bookings_by_status()])
        self.c["logins"].set_data([(d(r["d"]), int(r["failed"] or 0)) for r in stats.logins_by_day()])


# журнал аудита
class AuditTab(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx, self.page, self.size = ctx, 1, 50
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        self.user = QLineEdit(); self.user.setPlaceholderText(L("Пользователь", "User"))
        self.action = QComboBox(); self.action.addItem(tr("all"), None)
        for a in ("create", "update", "delete", "restore", "purge", "login", "logout", "login_failed", "export", "import", "state", "admin", "publish"):
            self.action.addItem(a, a)
        self.entity = QComboBox(); self.entity.addItem(tr("all"), None)
        for e in ("tour", "booking", "review", "route", "equipment", "river", "guide", "tourist", "user", "api", "user_session", "tour_equipment", "route_river"):
            self.entity.addItem(e, e)
        self.dfrom, self.dto = QLineEdit(), QLineEdit()
        for w, t in ((self.dfrom, L("с (ГГГГ-ММ-ДД)", "from (YYYY-MM-DD)")), (self.dto, L("по (ГГГГ-ММ-ДД)", "to (YYYY-MM-DD)"))):
            w.setPlaceholderText(t); w.setMaximumWidth(150)
        self.text = QLineEdit(); self.text.setPlaceholderText(L("Текст в данных", "Text in data"))
        for w in (self.user, self.action, self.entity, self.dfrom, self.dto, self.text):
            row.addWidget(w)
        row.addWidget(button(tr("find"), self.search, "primary"))
        lay.addLayout(row)
        self.table = SimpleTable([L("Время", "Time"), L("Кто", "Who"), L("Действие", "Action"), L("Объект", "Entity"), "ID", L("Было", "Before"), L("Стало", "After")], (130, 110, 100, 110, 50, 260))
        lay.addWidget(self.table, 1)
        bot = QHBoxLayout()
        self.lbl = QLabel(); bot.addWidget(self.lbl); bot.addStretch()
        for fmt in ("csv", "xlsx", "json", "pdf"):
            bot.addWidget(button(L("Экспорт ", "Export ") + fmt.upper(), lambda f=fmt: self.export(f)))
        bot.addWidget(button(L("Очистить старше 90 дн.", "Purge older than 90 d"), self.purge, "danger"))
        bot.addWidget(button("◀", lambda: self.goto(self.page - 1))); bot.addWidget(button("▶", lambda: self.goto(self.page + 1)))
        lay.addLayout(bot)
        self.search()

    def _q(self, page, size):
        return audit.search(self.user.text() or None, self.action.currentData(), self.entity.currentData(), self.dfrom.text() or None,
                            self.dto.text() or None, self.text.text() or None, page, size)

    def search(self):
        self.page = 1; self.load()

    def load(self):
        try:
            rows, total = self._q(self.page, self.size)
        except Exception as e:                           
            return show_error(self, str(e))
        self.table.fill([[i18n.fmt_datetime(r["created_at"]), r["user_login"], r["action"], r["entity"], r["entity_id"], r["old_data"], r["new_data"]] for r in rows])
        self.lbl.setText(f"{tr('total')}: {total}  ·  {tr('page')} {self.page}")
        self.total = total

    def goto(self, p):
        if 1 <= p <= max(1, -(-self.total // self.size)):
            self.page = p; self.load()

    def export(self, fmt):
        path, _ = QFileDialog.getSaveFileName(self, tr("export"), str(config.EXPORT_DIR / f"audit.{fmt}"), f"*.{fmt}")
        if not path:
            return
        rows, _ = self._q(1, 100000)
        heads = [("created_at", L("Время", "Time")), ("user_login", L("Кто", "Who")), ("action", L("Действие", "Action")), ("entity", L("Объект", "Entity")),
                 ("entity_id", "ID"), ("old_data", L("Было", "Before")), ("new_data", L("Стало", "After"))]
        tasks.run_async(importexport.export_file, path, fmt, heads, rows, None, "Audit",
                        on_done=lambda p: self.ctx.toast(tr("export"), tr("exported", path=p.split("/")[-1]), "ok"), on_fail=lambda m: show_error(self, m))
        audit.log(auth.actor(self.ctx.user), "export", "audit", new={"format": fmt, "rows": len(rows)})

    def purge(self):
        if confirm(self, L("Удалить записи аудита старше 90 дней?", "Delete audit records older than 90 days?")):
            n = audit.purge_older_than(90); self.ctx.toast(tr("delete"), str(n), "ok"); self.load()


# логи приложения
class LogsTab(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        self.level = QComboBox(); self.level.addItem(tr("all"), None)
        for lv in ("DEBUG", "INFO", "WARNING", "ERROR"):
            self.level.addItem(lv, lv)
        self.text = QLineEdit(); self.text.setPlaceholderText(tr("search")); self.text.returnPressed.connect(self.reload)
        self.level.currentIndexChanged.connect(self.reload)
        row.addWidget(self.level); row.addWidget(self.text, 1); row.addWidget(button(tr("refresh"), self.reload))
        row.addWidget(QLabel(tr("log_level")))
        self.cur = QComboBox()
        for lv in ("DEBUG", "INFO", "WARNING", "ERROR"):
            self.cur.addItem(lv, lv)
        self.cur.setCurrentText(config.LOG_LEVEL if config.LOG_LEVEL in ("DEBUG", "INFO", "WARNING", "ERROR") else "INFO")
        self.cur.currentIndexChanged.connect(self.set_level)
        row.addWidget(self.cur)
        row.addWidget(button(tr("rotate_logs"), self.rotate))
        for fmt in ("csv", "json"):
            row.addWidget(button(fmt.upper(), lambda f=fmt: self.export(f)))
        lay.addLayout(row)
        self.table = SimpleTable([L("Время", "Time"), L("Уровень", "Level"), L("Модуль", "Module"), L("Сообщение", "Message")], (140, 80, 110))
        lay.addWidget(self.table, 1)
        lay.addWidget(hint_label(L("В журнале маскируются e-mail, телефоны, пароли, токены и ключи API.", "E-mails, phones, passwords, tokens and API keys are masked in the log.")))
        self.reload()

    def reload(self):
        self.rows = logs.read(self.level.currentData(), self.text.text() or None, 1000)
        self.table.fill([[r["ts"], r["level"], r["logger"], r["msg"]] for r in self.rows])

    def set_level(self):
        lv = self.cur.currentData()
        logs.set_level(lv)
        db.execute("REPLACE INTO app_setting(`key`, value, is_secret, updated_by) VALUES ('log_level', %s, 0, %s)", (lv, self.ctx.user["id"]))
        self.ctx.toast(tr("log_level"), lv, "ok")

    def rotate(self):
        logs.rotate_now(); self.reload(); self.ctx.toast(tr("rotate_logs"), "", "ok")

    def export(self, fmt):
        path, _ = QFileDialog.getSaveFileName(self, tr("export"), str(config.EXPORT_DIR / f"app-log.{fmt}"), f"*.{fmt}")
        if path:
            heads = [("ts", L("Время", "Time")), ("level", L("Уровень", "Level")), ("logger", L("Модуль", "Module")), ("msg", L("Сообщение", "Message"))]
            importexport.export_file(path, fmt, heads, self.rows, None, "Log")
            self.ctx.toast(tr("export"), path.split("/")[-1], "ok")


# импорты
class ImportsTab(QWidget):
    def __init__(self, ctx):
        super().__init__()
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0)
        top = QHBoxLayout(); top.addStretch(); top.addWidget(button(tr("refresh"), self.reload)); lay.addLayout(top)
        self.table = SimpleTable(["#", L("Кто", "Who"), L("Объект", "Entity"), L("Файл", "File"), L("Состояние", "State"), L("Всего", "Total"), "OK", L("Ошибок", "Errors"), L("Начат", "Started"), L("Завершён", "Finished")],
                                 (50, 100, 90, 180, 100, 60, 50, 70, 130))
        lay.addWidget(self.table, 1)
        self.reload()

    def reload(self):
        rows = db.query("SELECT j.*, u.login FROM import_job j LEFT JOIN app_user u ON u.id=j.user_id ORDER BY j.id DESC LIMIT 200")
        self.table.fill([[r["id"], r["login"], r["entity"], r["filename"], i18n.tr_value(r["status"]), r["total_rows"], r["ok_rows"], r["error_rows"],
                          i18n.fmt_datetime(r["created_at"]), i18n.fmt_datetime(r["finished_at"])] for r in rows])


# резервные копии
class BackupTab(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0)
        self.info = QLabel(); lay.addWidget(self.info)
        self.table = SimpleTable([tr("adm_backup_file") if "adm_backup_file" in i18n.TEXT else L("Файл", "File"), L("Размер", "Size"), L("Создана", "Created")], (320, 110))
        lay.addWidget(self.table, 1)
        row = QHBoxLayout()
        row.addWidget(button(tr("backup_create"), self.create, "primary")); row.addWidget(button(tr("backup_restore"), self.restore, "danger"))
        row.addWidget(button(tr("backup_verify"), self.verify)); row.addWidget(button(tr("delete"), self.delete))
        row.addWidget(button(L("Открыть папку", "Open folder"), self.open_dir)); row.addStretch()
        lay.addLayout(row)
        st = backup.settings()
        box = QFrame(); box.setObjectName("glass"); f = QHBoxLayout(box)
        self.dir = QLineEdit(str(st["dir"])); self.every = QSpinBox(); self.every.setRange(0, 720); self.every.setValue(st["every_hours"])
        self.keep = QSpinBox(); self.keep.setRange(1, 365); self.keep.setValue(st["keep"])
        f.addWidget(QLabel(tr("backup_folder") + ":")); f.addWidget(self.dir, 1); f.addWidget(button("…", self.browse))
        f.addWidget(QLabel(tr("backup_every") + ":")); f.addWidget(self.every); f.addWidget(QLabel(tr("backup_keep") + ":")); f.addWidget(self.keep)
        f.addWidget(button(tr("save"), self.save_settings))
        lay.addWidget(box)
        self.reload()

    def reload(self):
        try:
            ver = migrations.current_version()
        except Exception:                              
            ver = "?"
        self.items = backup.list_backups(self.dir.text() or None)
        self.info.setText(L(f"Версия схемы БД: {ver}.  Копий: {len(self.items)}", f"DB schema version: {ver}.  Backups: {len(self.items)}"))
        self.table.fill([[b["name"], f"{b['size'] / 1024:.1f} KB", i18n.fmt_datetime(b["created"])] for b in self.items])

    def selected(self):
        r = self.table.currentRow()
        return self.items[r] if 0 <= r < len(self.items) else None

    def _progress(self, title):
        dlg = QProgressDialog(title + "…", None, 0, 100, self)
        dlg.setWindowTitle(title); dlg.setWindowModality(Qt.WindowModality.WindowModal); dlg.setMinimumDuration(0); dlg.setAutoClose(False); dlg.setValue(0)
        return dlg

    def create(self):
        dlg = self._progress(tr("backup_create"))

        def done(p):
            dlg.close(); self.ctx.toast(tr("backup_create"), p.name, "ok"); backup.prune(self.dir.text() or None, self.keep.value()); self.reload()
        tasks.run_async(backup.create_backup, self.ctx.user, self.dir.text() or None, on_done=done,
                        on_fail=lambda m: (dlg.close(), show_error(self, m)), on_progress=dlg.setValue)

    def restore(self):
        b = self.selected()
        if not b or not confirm(self, tr("backup_confirm")):
            return
        dlg = self._progress(tr("backup_restore"))

        def done(counts):
            dlg.close(); self.ctx.toast(tr("backup_restore"), f"{sum(counts.values())} " + L("строк", "rows"), "ok")
            QTimer.singleShot(1500, self.ctx.relogin)                  # сессии удалены — входим заново
        tasks.run_async(backup.restore, self.ctx.user, b["path"], on_done=done, on_fail=lambda m: (dlg.close(), show_error(self, m)), on_progress=dlg.setValue)

    def verify(self):
        b = self.selected()
        if b:
            tasks.run_async(backup.verify_backup, b["path"], on_done=lambda r: show_info(self, ("✔ " if r[0] else "✘ ") + r[1]),
                            on_fail=lambda m: show_error(self, m))

    def delete(self):
        b = self.selected()
        if b and confirm(self, tr("confirm_delete")):
            b["path"].unlink(missing_ok=True); self.reload()

    def open_dir(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.dir.text()))

    def browse(self):
        d = QFileDialog.getExistingDirectory(self, tr("backup_folder"), self.dir.text())
        if d:
            self.dir.setText(d)

    def save_settings(self):
        backup.save_settings(self.ctx.user, self.dir.text(), self.every.value(), self.keep.value())
        self.ctx.toast(tr("save"), "", "ok"); self.reload()


# панель
class AdminPanel(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0)
        if not (rbac.is_admin_panel_allowed(ctx.role) and getattr(ctx.session, "second_factor_ok", False)):
            lay.addWidget(hint_label(tr("admin_2fa_required")))
            return
        tabs = QTabWidget(); lay.addWidget(tabs)
        tabs.setUsesScrollButtons(False)                  
        tabs.tabBar().setElideMode(Qt.TextElideMode.ElideRight); tabs.tabBar().setExpanding(False)
        self.pages = []
        up = users_tab(ctx); up.crumbs = False
        tabs.addTab(up, tr("adm_users"))
        content = QTabWidget()
        for k in ("tour", "booking", "review", "route", "river", "equipment", "guide", "tourist"):
            pg = EntityPage(k, ctx); pg.crumbs = False
            content.addTab(pg, tr("nav_" + k))
        tabs.addTab(content, L("Данные", "Data"))
        self.api, self.cache = ApiTab(ctx), CacheTab(ctx)
        tabs.addTab(self.api, tr("adm_api")); tabs.addTab(self.cache, tr("adm_cache")); tabs.addTab(StatsTab(ctx), tr("adm_stats"))
        tabs.addTab(AuditTab(ctx), tr("adm_audit")); tabs.addTab(LogsTab(ctx), tr("adm_logs")); tabs.addTab(ImportsTab(ctx), tr("adm_imports"))
        tabs.addTab(BackupTab(ctx), tr("nav_backup"))
        tabs.currentChanged.connect(lambda _: self.refresh_current(tabs))
        crumbs = lambda: ctx.set_crumbs([tabs.tabText(tabs.currentIndex())] + ([content.tabText(content.currentIndex())] if tabs.currentWidget() is content else []))   
        if hasattr(ctx, "set_crumbs"):
            tabs.currentChanged.connect(lambda _: crumbs()); content.currentChanged.connect(lambda _: crumbs())
        self.tabs = tabs

    def refresh_current(self, tabs):
        w = tabs.currentWidget()
        if hasattr(w, "reload"):
            w.reload()

    def refresh_cache(self):
        if hasattr(self, "cache"):
            self.cache.reload(); self.api.reload()
