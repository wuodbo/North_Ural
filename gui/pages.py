from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QPlainTextEdit, QScrollArea, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, QAbstractItemView, QHeaderView)

import dbconnect as db
from core import auth, i18n, notify, rbac, states
from core import catalog
from core.repo import Repo
from core.states import StateError
from gui.forms import err_text
from gui.widgets import button, clear_layout, hint_label, show_error, show_info, title_label

tr = i18n.tr


def qr_pixmap(text, size=200):
    import qrcode
    img = qrcode.make(text).convert("RGBA").resize((size, size))
    qi = QImage(img.tobytes("raw", "RGBA"), size, size, QImage.Format.Format_RGBA8888)
    return QPixmap.fromImage(qi.copy())


# главная
class HomePage(QWidget):

    def __init__(self, ctx, kind=None):
        super().__init__()
        self.ctx = ctx
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(QLabel(tr("search")))
        top = QHBoxLayout()
        self.edit = QLineEdit(); self.edit.setPlaceholderText(tr("login_ph").replace("логин", "запрос") if i18n.language() == "ru" else "Enter a query")
        self.edit.returnPressed.connect(self.reload)
        self.kind = QComboBox(); self.kind.addItem(tr("nav_tour"), "tour"); self.kind.addItem(tr("nav_guide"), "guide")
        self.kind.currentIndexChanged.connect(self.reload)
        if kind:                                          # страница «Гиды» для туриста: без переключателя
            self.kind.blockSignals(True); self.kind.setCurrentIndex(self.kind.findData(kind)); self.kind.blockSignals(False); self.kind.hide()
        top.addWidget(self.edit, 1); top.addWidget(self.kind); top.addWidget(button(tr("find"), self.reload, "primary"))
        lay.addLayout(top)
        lay.addWidget(QLabel(("Результаты поиска" if i18n.language() == "ru" else "Search results")))
        self.area = QScrollArea(); self.area.setWidgetResizable(True); self.area.setFrameShape(QFrame.Shape.NoFrame)
        self.box = QWidget(); self.box.setObjectName("Transparent")
        self.vl = QVBoxLayout(self.box); self.vl.setSpacing(10); self.vl.addStretch()
        self.area.setWidget(self.box)
        wrap = QFrame(); wrap.setObjectName("glass"); w = QVBoxLayout(wrap); w.addWidget(self.area)
        lay.addWidget(wrap, 1)
        self.reload()

    def reload(self):
        clear_layout(self.vl, keep_last=1)
        key = self.kind.currentData()
        try:
            rows, total = Repo(key, self.ctx.user).list(search=self.edit.text().strip() or None, size=40,
                                                          sort=[("rating", "desc")] if key == "guide" else None)
        except Exception as e:                        
            self.ctx.toast(tr("err_offline"), str(e), "error"); return
        for r in rows:
            self.vl.insertWidget(self.vl.count() - 1, self._card(key, r))
        if not rows:
            self.vl.insertWidget(0, hint_label("—"))
        self.box.setMinimumHeight(sum(self.vl.itemAt(i).widget().sizeHint().height() + 10 for i in range(self.vl.count() - 1)) + 10)

    def _card(self, key, r):
        from gui.visuals import PhotoLabel
        card = QFrame(); card.setObjectName("glass")
        h = QHBoxLayout(card); h.setContentsMargins(12, 10, 14, 10); h.setSpacing(12)
        ru = i18n.language() == "ru"
        if key == "guide":
            name = f"{r['last_name']} {r['first_name']}"
            h.addWidget(PhotoLabel("guide", r["id"], name, 72, 72, 8), 0, Qt.AlignmentFlag.AlignTop)
            sub, info = ("Гид" if ru else "Guide"), f"{'Квалификация' if ru else 'Qualification'}: {r['qualification']}\n{tr('nav_review')} ★ {i18n.fmt_number(r['rating'], 1)}"
        else:
            name = r["name"]
            h.addWidget(PhotoLabel("tour", r["id"], name, 96, 72, 8), 0, Qt.AlignmentFlag.AlignTop)
            sub = f"{'Гид' if ru else 'Guide'}: {r['guide']}"
            info = f"{i18n.fmt_date(r['start_date'])} – {i18n.fmt_date(r['end_date'])}   ·   {'Свободно мест' if ru else 'Free seats'}: {r['free_seats']}\n{r['route']}"
        v = QVBoxLayout(); v.setSpacing(2)
        t = QLabel(name); t.setStyleSheet("font-size: 15px;"); t.setWordWrap(True); v.addWidget(t)
        v.addWidget(QLabel(sub)); v.addWidget(hint_label(info))
        h.addLayout(v, 1)
        h.addWidget(button(tr("details"), lambda r=r: self.details(key, r)), 0, Qt.AlignmentFlag.AlignVCenter)
        return card

    def details(self, key, r):
        from gui.tourist import GuideDialog, TourDetails
        (TourDetails if key == "tour" else GuideDialog)(self.ctx, r, self).exec()


# уведомления
class NotificationsPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        lay = QHBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0)
        left = QVBoxLayout()
        top = QHBoxLayout()
        self.type = QComboBox(); self.type.addItem(tr("all"), None)
        for t in notify.TYPES:
            self.type.addItem(tr("t_" + t), t)
        self.type.currentIndexChanged.connect(self.reload)
        self.unread = QCheckBox("Только непрочитанные" if i18n.language() == "ru" else "Unread only"); self.unread.stateChanged.connect(self.reload)
        top.addWidget(self.type); top.addWidget(self.unread); top.addStretch()
        left.addLayout(top)
        btns = QHBoxLayout(); btns.setSpacing(8)                    # кнопки отдельной строкой — не налезают друг на друга
        btns.addWidget(button(tr("mark_read"), self.mark_read)); btns.addWidget(button(tr("refresh"), self.reload)); btns.addStretch()
        left.addLayout(btns)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels([("Дата" if i18n.language() == "ru" else "Date"), ("Тип" if i18n.language() == "ru" else "Type"),
                                              ("Заголовок" if i18n.language() == "ru" else "Title"), ("Текст" if i18n.language() == "ru" else "Text")])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows); self.table.setAlternatingRowColors(True)
        for i, w in enumerate((130, 120, 220)):
            self.table.setColumnWidth(i, w)
        left.addWidget(self.table, 1)
        lay.addLayout(left, 1)
        # настройки типов
        side = QFrame(); side.setObjectName("glass"); sl = QVBoxLayout(side)
        sl.addWidget(title_label(tr("notif_types")))
        g = QGridLayout(); g.addWidget(QLabel(""), 0, 0); g.addWidget(QLabel(tr("popup")), 0, 1); g.addWidget(QLabel(tr("os_notify")), 0, 2)
        self.chk = {}
        st = notify.settings(ctx.user["id"])
        for r, t in enumerate(notify.TYPES, 1):
            g.addWidget(QLabel(tr("t_" + t)), r, 0)
            a, b = QCheckBox(), QCheckBox()
            a.setChecked(st[t]["popup"]); b.setChecked(st[t]["os_notify"])
            a.stateChanged.connect(lambda _, t=t: self.save_setting(t)); b.stateChanged.connect(lambda _, t=t: self.save_setting(t))
            g.addWidget(a, r, 1); g.addWidget(b, r, 2)
            self.chk[t] = (a, b)
        sl.addLayout(g); sl.addStretch()
        side.setFixedWidth(300)
        lay.addWidget(side)
        self.reload()

    def save_setting(self, t):
        a, b = self.chk[t]
        notify.set_setting(self.ctx.user["id"], t, a.isChecked(), b.isChecked())

    def reload(self):
        rows, _ = notify.journal(self.ctx.user["id"], self.type.currentData(), self.unread.isChecked(), 1, 200)
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            vals = [i18n.fmt_datetime(r["created_at"]), tr("t_" + r["type"]), r["title"], r["body"]]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if not r["is_read"]:
                    f = it.font(); f.setBold(True); it.setFont(f)
                self.table.setItem(i, c, it)

    def mark_read(self):
        notify.mark_read(self.ctx.user["id"]); self.reload(); self.ctx.refresh_badge()


# профиль
class PasswordDialog(QDialog):
    def __init__(self, user, forced=False, parent=None):
        super().__init__(parent)
        self.user = user
        self.setWindowTitle(tr("change_password")); self.setMinimumWidth(380)
        lay = QVBoxLayout(self)
        if forced:
            lay.addWidget(hint_label(tr("must_change")))
        form = QFormLayout()
        self.old, self.new = QLineEdit(), QLineEdit()
        for e in (self.old, self.new):
            e.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow(tr("old_password"), self.old); form.addRow(tr("new_password"), self.new)
        lay.addLayout(form)
        self.err = QLabel(); self.err.setObjectName("error"); self.err.setWordWrap(True); lay.addWidget(self.err)
        row = QHBoxLayout(); row.addStretch()
        if not forced:
            row.addWidget(button(tr("cancel"), self.reject))
        row.addWidget(button(tr("save"), self.save, "primary")); lay.addLayout(row)

    def save(self):
        errs = auth.change_password(self.user["id"], self.old.text(), self.new.text())
        if errs:
            self.err.setText("\n".join(err_text(e) for e in errs)); return
        self.accept()


class ProfilePage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        u = ctx.user
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0)
        card = QFrame(); card.setObjectName("glass"); cl = QFormLayout(card)
        for lbl, val in ((tr("login_lbl"), u["login"]), (tr("role"), i18n.tr_value(u["role"])),
                         ("E-mail", u["email"]), (("Телефон" if i18n.language() == "ru" else "Phone"), u.get("phone") or "—"),
                         ("2FA", tr("yes") if u["totp_enabled"] else tr("no"))):
            cl.addRow(lbl + ":", QLabel(str(val)))
        self.lang = QComboBox(); self.lang.addItem("Русский", "ru"); self.lang.addItem("English", "en")
        self.lang.setCurrentIndex(0 if i18n.language() == "ru" else 1)
        self.lang.currentIndexChanged.connect(lambda: ctx.set_language(self.lang.currentData()))
        cl.addRow(tr("language") + ":", self.lang)
        lay.addWidget(card)
        gid = catalog.guide_id_of_user(u["id"]) if ctx.role == "guide" else None
        if gid:                                           # гид сам загружает своё фото — его видят туристы и гости
            from gui.visuals import PhotoControls, PhotoLabel
            pf = QFrame(); pf.setObjectName("glass"); pl = QHBoxLayout(pf); pl.setContentsMargins(14, 12, 14, 12); pl.setSpacing(14)
            photo = PhotoLabel("guide", gid, f"{u['last_name']} {u['first_name']}", 110, 110, 10); pl.addWidget(photo)
            col = QVBoxLayout(); col.addWidget(title_label(tr("my_photo"))); col.addWidget(PhotoControls(ctx, "guide", gid, photo)); col.addStretch()
            pl.addLayout(col, 1); lay.addWidget(pf)
        row = QHBoxLayout()
        row.addWidget(button(tr("change_password"), self.change_pwd))
        if u["totp_enabled"]:
            row.addWidget(button(tr("backup_codes"), self.new_codes))
        if ctx.role != "admin":                            # у админа 2FA обязательна и всегда включена
            if u["totp_enabled"]:
                row.addWidget(button(tr("disable_2fa"), self.disable_2fa))
            else:
                row.addWidget(button(tr("enable_2fa"), self.enable_2fa, "primary"))
        row.addWidget(button(tr("end_sessions"), self.end_sessions)); row.addStretch()
        lay.addLayout(row)
        lay.addWidget(title_label(("Активные сессии" if i18n.language() == "ru" else "Active sessions")))
        self.sess = QTableWidget(0, 3)
        self.sess.setHorizontalHeaderLabels([("Клиент" if i18n.language() == "ru" else "Client"), ("Начало" if i18n.language() == "ru" else "Started"),
                                             ("Истекает" if i18n.language() == "ru" else "Expires")])
        self.sess.horizontalHeader().setStretchLastSection(True); self.sess.verticalHeader().hide()
        self.sess.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        lay.addWidget(self.sess, 1)
        self.reload()

    def reload(self):
        rows = auth.sessions_of(self.ctx.user["id"])
        self.sess.setRowCount(len(rows))
        for i, r in enumerate(rows):
            for c, v in enumerate((r["client_info"], i18n.fmt_datetime(r["created_at"]), i18n.fmt_datetime(r["expires_at"]))):
                self.sess.setItem(i, c, QTableWidgetItem(v or ""))

    def change_pwd(self):
        if PasswordDialog(self.ctx.user, False, self).exec():
            self.ctx.toast(tr("change_password"), "", "ok")

    def enable_2fa(self):
        from gui.login import EnrollDialog
        d = EnrollDialog(self.ctx.user, self)
        if d.exec():
            if d.session:
                auth.logout(d.session)                     # сессия, созданная мастером, не нужна: текущая остаётся
            self.ctx.user["totp_enabled"] = 1
            self.ctx.toast(tr("enable_2fa"), tr("2fa_enabled"), "ok")
            self.ctx.window_.open_shell(self.ctx.session)  # перерисовать профиль

    def disable_2fa(self):
        from PySide6.QtWidgets import QInputDialog, QLineEdit as _LE
        pwd, ok = QInputDialog.getText(self, tr("disable_2fa"), tr("disable_2fa_pwd"), _LE.EchoMode.Password)
        if not ok:
            return
        if auth.disable_totp(self.ctx.user["id"], pwd):
            self.ctx.user["totp_enabled"] = 0
            self.ctx.toast(tr("disable_2fa"), tr("2fa_disabled"), "ok")
            self.ctx.window_.open_shell(self.ctx.session)
        else:
            show_error(self, tr("err_password"))

    def new_codes(self):
        from gui.login import BackupCodesDialog
        BackupCodesDialog(auth.regenerate_backup_codes(self.ctx.user["id"]), self).exec()

    def end_sessions(self):
        auth.revoke_all(self.ctx.user["id"], auth.actor(self.ctx.user))
        self.ctx.toast(tr("end_sessions"), "", "ok"); self.ctx.relogin()
