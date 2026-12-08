from PySide6.QtCore import QSettings, QTimer, Qt
from PySide6.QtGui import QAction, QColor, QIcon, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QFrame, QHBoxLayout, QLabel, QMainWindow, QMessageBox, QPushButton, QStackedWidget,
                               QSystemTrayIcon, QVBoxLayout, QWidget)

import dbconnect as db
from core import api_clients, auth, backup, cache, i18n, logs, notify, rbac
from gui import tasks
from gui.admin import AdminPanel
from gui.entity_page import EntityPage
from gui.login import LoginWindow
from gui.pages import HomePage, NotificationsPage, ProfilePage
from gui.guide_ui import GuideBookings, GuideHome, GuideReviews, GuideTools
from gui.tourist import GuidesPage, TouristHome, TouristReviews, TripsPage
from gui.widgets import ToastManager, button, clear_layout, hint_label

tr = i18n.tr
log = logs.get("ui")

NAV = {
    "guest": ["home", "guide", "review"],
    "tourist": ["home", "trips", "review", "guide", "notifications", "profile"],
    "guide": ["home", "booking", "review", "tables", "notifications", "profile"],
    "admin": ["home", "tour", "booking", "review", "route", "guide", "tourist", "notifications", "profile", "admin"],
}
ENTITY_PAGES = {"tour", "booking", "review", "route", "river", "equipment", "guide", "tourist"}   # только для администратора


def app_icon():
    pm = QPixmap(64, 64); pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QColor(35, 95, 55)); p.setPen(QColor(235, 245, 235)); p.drawEllipse(4, 4, 56, 56)
    p.setPen(QColor(255, 255, 255)); f = p.font(); f.setPointSize(26); f.setBold(True); p.setFont(f)
    p.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter, "СУ"); p.end()
    return QIcon(pm)


class MainShell(QWidget):

    def __init__(self, window, session):
        super().__init__()
        self.window_, self.session = window, session
        self.user = session.user if session else None
        self.role = self.user["role"] if self.user else "guest"
        self.settings = QSettings("NorthUral", "SeverUral")
        self.pages, self.buttons, self.history, self.hpos = {}, {}, [], -1
        self._building = False
        outer = QHBoxLayout(self); outer.setContentsMargins(16, 16, 16, 16); outer.setSpacing(14)
        # боковая панель
        side = self.side = QFrame(); side.setObjectName("glass"); side.setFixedWidth(220)
        sl = QVBoxLayout(side); sl.setContentsMargins(14, 14, 14, 14); sl.setSpacing(6)
        head = QHBoxLayout()
        if self.role == "guide":                                    # фото гида рядом с именем; у остальных ролей пустого квадрата нет
            from core import catalog
            from gui.visuals import PhotoLabel
            gid = catalog.guide_id_of_user(self.user["id"])
            if gid:
                head.addWidget(PhotoLabel("guide", gid, f"{self.user['last_name']} {self.user['first_name']}", 44, 44, 8))
        who = QVBoxLayout(); who.setSpacing(0)
        name = QLabel((f"{self.user['first_name']} {self.user['last_name']}" if self.user else (i18n.tr_value("guest"))))
        name.setWordWrap(True)
        role = QLabel(i18n.tr_value(self.role)); role.setObjectName("hint")
        who.addWidget(name)
        if self.user:                                    # у гостя «Гость» показываем один раз
            who.addWidget(role)
        head.addLayout(who, 1)
        sl.addLayout(head); sl.addSpacing(8)
        self.group = QButtonGroup(self); self.group.setExclusive(True)
        for key in NAV[self.role]:
            b = QPushButton(self._label(key)); b.setObjectName("nav"); b.setCheckable(True)
            b.clicked.connect(lambda _=False, k=key: self.go(k))
            self.group.addButton(b); self.buttons[key] = b; sl.addWidget(b)
        sl.addStretch()
        self.lang = QComboBox(); self.lang.addItem("Русский", "ru"); self.lang.addItem("English", "en")
        self.lang.setCurrentIndex(0 if i18n.language() == "ru" else 1)
        self.lang.currentIndexChanged.connect(lambda: self.set_language(self.lang.currentData()))
        sl.addWidget(self.lang)
        sl.addWidget(button(tr("logout") if self.user else tr("sign_in_short"), self.relogin))
        outer.addWidget(side)
        # правая часть
        right = QVBoxLayout(); right.setSpacing(10)
        bar = QHBoxLayout()
        self.back_btn = button("◀", self.back, tip=tr("back") + " (Alt+←)"); self.fwd_btn = button("▶", self.forward, tip=tr("forward") + " (Alt+→)")
        for b in (self.back_btn, self.fwd_btn):
            b.setFixedWidth(40)
        self.title = QLabel(); self.title.setObjectName("title")
        bar.addWidget(self.back_btn); bar.addWidget(self.fwd_btn); bar.addWidget(self.title, 1)
        fs = button("⛶", lambda: getattr(self.window_, "toggle_fullscreen", lambda: None)(), tip=("Во весь экран (F11)" if i18n.language() == "ru" else "Full screen (F11)"))
        fs.setFixedWidth(44); bar.addWidget(fs)
        right.addLayout(bar)
        self.crumb_row = QHBoxLayout(); self.crumb_row.setContentsMargins(4, 0, 0, 0); self.crumb_row.setSpacing(4)
        right.addLayout(self.crumb_row)
        self.stack = QStackedWidget(); right.addWidget(self.stack, 1)
        outer.addLayout(right, 1)
        self.toasts = ToastManager(self)
        # сочетания клавиш
        for seq, fn in (("Ctrl+F", self.focus_search), ("Ctrl+I", lambda: self._page_call("do_import")),
                        ("Ctrl+E", lambda: self._page_call("do_export")), ("Ctrl+Shift+R", self.sync_now),
                        ("Alt+Left", self.back), ("Alt+Right", self.forward)):
            QShortcut(QKeySequence(seq), self, activated=fn)
        # таймеры и трей
        self.tray = None
        if self.user:
            if QSystemTrayIcon.isSystemTrayAvailable():
                self.tray = QSystemTrayIcon(app_icon(), self); self.tray.show()
            self.t_notify = QTimer(self, interval=10_000, timeout=self.poll_notifications); self.t_notify.start()
            self.t_session = QTimer(self, interval=60_000, timeout=self.check_session); self.t_session.start()
            self.t_cache = QTimer(self, timeout=self.cleanup_cache)
            self.t_sync = QTimer(self, interval=60_000, timeout=self.scheduled_sync); self.t_sync.start()
            if self.role == "admin":
                self.t_backup = QTimer(self, interval=3_600_000, timeout=self.scheduled_backup); self.t_backup.start()
                QTimer.singleShot(5000, self.scheduled_backup)
            self.apply_schedule()
            QTimer.singleShot(1500, self.poll_notifications)
        start = self.settings.value(f"lastpage/{(self.user or {}).get('id', 0)}", "home")
        self.go(start if start in NAV[self.role] else "home")

    # навигация
    def _label(self, key):
        if self.role in ("tourist", "guest") and key in ("home", "trips", "review", "guide"):
            return {"home": tr("nav_find"), "trips": tr("nav_trips"), "review": tr("nav_review"), "guide": tr("nav_guide")}[key]
        if self.role == "guide" and key == "home":
            return tr("nav_mytours")
        return tr("nav_" + key)

    def _make(self, key):
        if self.role in ("tourist", "guest"):
            if key == "home":
                return TouristHome(self)
            if key == "trips":
                return TripsPage(self)
            if key == "review":
                return TouristReviews(self)
            if key == "guide":
                return GuidesPage(self)
        if self.role == "guide":
            if key == "home":
                return GuideHome(self)
            if key == "booking":
                return GuideBookings(self)
            if key == "review":
                return GuideReviews(self)
            if key == "tables":
                return GuideTools(self)
        if key == "home":
            return HomePage(self)
        if key in ENTITY_PAGES:
            return EntityPage(key, self)
        if key == "notifications":
            return NotificationsPage(self)
        if key == "profile":
            return ProfilePage(self)
        if key == "admin":
            return AdminPanel(self)

    def resizeEvent(self, e):                            # адаптив: на широком экране боковое меню чуть шире
        super().resizeEvent(e)
        side = getattr(self, "side", None)
        w = 220 if self.width() < 1400 else 260
        if side is not None and side.width() != w:
            side.setFixedWidth(w)

    def go(self, key, push=True):
        if key not in self.pages:
            self.pages[key] = self._make(key)
            self.stack.addWidget(self.pages[key])
        w = self.pages[key]
        self.stack.setCurrentWidget(w)
        self.buttons[key].setChecked(True)
        self.title.setText(self._label(key))
        self.current = key
        if hasattr(w, "reload") and key in ("notifications", "profile", "home", "trips", "review", "booking", "guide"):
            w.reload()
        self.set_crumbs([])
        if push:
            self.history = self.history[:self.hpos + 1] + [key]; self.hpos = len(self.history) - 1
        self.back_btn.setEnabled(self.hpos > 0); self.fwd_btn.setEnabled(self.hpos < len(self.history) - 1)
        self.settings.setValue(f"lastpage/{(self.user or {}).get('id', 0)}", key)

    def set_crumbs(self, extra):
        clear_layout(self.crumb_row)
        cur = getattr(self, "current", "home")
        trail = [(self._label("home"), "home")] + ([(self._label(cur), cur)] if cur != "home" else [])
        items = [(t, k) for t, k in trail] + [(t, None) for t in extra]
        for i, (text, key) in enumerate(items):
            last = i == len(items) - 1
            b = QPushButton(text); b.setObjectName("link"); b.setFlat(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor if key and not last else Qt.CursorShape.ArrowCursor)
            if key and not last:
                b.clicked.connect(lambda _=False, k=key: self.go(k))
            else:
                b.setStyleSheet("QPushButton#link { color: white; }")
            self.crumb_row.addWidget(b)
            if not last:
                sep = QLabel("›"); sep.setObjectName("hint"); self.crumb_row.addWidget(sep)
        self.crumb_row.addStretch()

    def back(self):
        if self.hpos > 0:
            self.hpos -= 1; self.go(self.history[self.hpos], push=False)

    def forward(self):
        if self.hpos < len(self.history) - 1:
            self.hpos += 1; self.go(self.history[self.hpos], push=False)

    def focus_search(self):
        from PySide6.QtWidgets import QAbstractSpinBox, QLineEdit, QTabWidget
        w = self.pages.get(getattr(self, "current", None))
        while w is not None and not hasattr(w, "focus_search"):
            tabs = [t for t in w.findChildren(QTabWidget) if t.isVisible()]
            if not tabs:
                break
            w = tabs[0].currentWidget()
        if w is None:
            return
        if hasattr(w, "focus_search"):
            return w.focus_search()
        for e in w.findChildren(QLineEdit):              # страницы с карточками: первое видимое поле ввода
            if e.isVisible() and e.isEnabled() and not e.isReadOnly() and not isinstance(e.parent(), QAbstractSpinBox):
                e.setFocus(); e.selectAll(); return

    def _page_call(self, name):
        w = self.pages.get(getattr(self, "current", None))
        if w is not None and hasattr(w, name):
            getattr(w, name)()

    # контекст для страниц
    def toast(self, title, text="", kind="info"):
        self.toasts.show(title, text, kind)

    def set_language(self, lang):
        if lang == i18n.language():
            return
        i18n.set_language(lang)
        if self.user:
            db.execute("UPDATE app_user SET language=%s WHERE id=%s", (lang, self.user["id"]))
        self.window_.open_shell(self.session)

    def relogin(self):
        self.window_.logout()

    # уведомления
    def refresh_badge(self):
        if not self.user or "notifications" not in self.buttons:
            return
        n = notify.unread_count(self.user["id"])
        self.buttons["notifications"].setText(self._label("notifications") + (f"  ({n})" if n else ""))

    def poll_notifications(self):
        try:
            for n in notify.pending(self.user["id"]):
                kind = {"api": "error", "system": "warn", "review": "ok", "booking": "info"}.get(n["type"], "info")
                if n["popup"]:
                    self.toast(n["title"], n["body"], kind)
                if n["os_notify"] and self.tray:
                    self.tray.showMessage(n["title"], n["body"], QSystemTrayIcon.MessageIcon.Information, 5000)
            self.refresh_badge()
        except Exception as e:                           
            log.warning("Опрос уведомлений: %s", e)

    def check_session(self):
        if self.session and not auth.validate(self.session):
            self.toast(tr("err_denied"), "Session ended", "error")
            QTimer.singleShot(1200, self.relogin)

    # фоновые задачи
    def apply_schedule(self):
        r = db.one("SELECT value FROM app_setting WHERE `key`='cache_cleanup_min'")
        self.t_cache.start(int(r["value"] if r else 30) * 60_000)
        self.cleanup_cache()

    def cleanup_cache(self):
        tasks.run_async(cache.cleanup, on_done=lambda n: self._refresh_admin_cache() if n else None)

    def scheduled_backup(self):
        tasks.run_async(backup.run_scheduled, on_done=lambda p: (self.toast(("Резервная копия" if i18n.language() == "ru" else "Backup"), p.name, "ok") if p else None,
                                                                  self._refresh_admin_cache()), on_fail=lambda m: log.warning("Автокопия: %s", m))

    def scheduled_sync(self):
        try:
            if api_clients.due_sources():
                self.sync_now(silent=True)
        except Exception as e:                     
            log.warning("Планировщик API: %s", e)

    def sync_now(self, silent=False):
        if not rbac.can(self.role, "api", "update"):
            if not silent:
                self.toast(tr("err_denied"), "", "error")
            return
        if not silent:
            self.toast(tr("sync_now"), "…", "info")

        def done(res):
            bad = [r for r in res if r[2] == "error"]
            if not silent or bad:
                self.toast(tr("sync_now"), f"OK: {sum(1 for r in res if r[2] == 'ok')} · ERR: {len(bad)} · skip: {sum(1 for r in res if r[2] == 'skipped')}",
                           "error" if bad else "ok")
            self._refresh_admin_cache()
        tasks.run_async(api_clients.sync_all, self.user, on_done=done, on_fail=lambda m: self.toast(tr("sync_now"), m, "error"))

    def _refresh_admin_cache(self):
        w = self.pages.get("admin")
        if w is not None and hasattr(w, "refresh_cache"):
            w.refresh_cache()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.toasts._layout()

    def save_state(self):
        for w in self.pages.values():
            if hasattr(w, "save_state"):
                w.save_state()


class Window(QMainWindow):

    def __init__(self):
        super().__init__()
        self.setWindowTitle(tr("app_title"))
        self.setWindowIcon(app_icon())
        self.setMinimumSize(1024, 768)
        self.settings = QSettings("NorthUral", "SeverUral")
        self.stack = QStackedWidget(); self.setCentralWidget(self.stack)
        self.login = LoginWindow(); self.stack.addWidget(self.login)
        self.login.logged_in.connect(self.open_shell)
        self.login.guest.connect(lambda: self.open_shell(None))
        self.shell, self.session = None, None
        geo = self.settings.value("geometry")
        if geo:
            self.restoreGeometry(geo)
        else:
            self.resize(1180, 780)
        self.statusBar().hide()                              # нижняя строка состояния не нужна
        QShortcut(QKeySequence("F11"), self, activated=self.toggle_fullscreen)
        QShortcut(QKeySequence("Esc"), self, activated=lambda: self.isFullScreen() and self.showNormal())

    def toggle_fullscreen(self):
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def open_shell(self, session):
        if self.shell is not None:
            self.shell.save_state(); self.stack.removeWidget(self.shell); self.shell.deleteLater()
        if session is not None and session.user.get("language") in ("ru", "en") and not getattr(self, "_lang_chosen", False):
            i18n.set_language(session.user["language"]); self._lang_chosen = True
        self.session = session
        self.shell = MainShell(self, session)
        self.stack.addWidget(self.shell); self.stack.setCurrentWidget(self.shell)

    def logout(self):
        if self.session:
            try:
                auth.logout(self.session)
            except Exception:                     
                pass
        if self.shell is not None:
            self.shell.save_state(); self.stack.removeWidget(self.shell); self.shell.deleteLater(); self.shell = None
        self.session = None
        self.login.reset(); self.stack.setCurrentWidget(self.login)

    def closeEvent(self, e):
        self.settings.setValue("geometry", self.saveGeometry())
        if self.shell is not None:
            self.shell.save_state()
        if self.session:
            try:
                auth.logout(self.session)
            except Exception:                    
                pass
        super().closeEvent(e)


def db_info():
    try:
        return db.one("SELECT VERSION() v")["v"]
    except Exception:                              
        return "—"
