from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QDialog, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget)

import config
from core import auth, i18n
from gui.forms import err_text
from gui.pages import qr_pixmap
from gui.widgets import button, hint_label, set_error, show_error, show_info, title_label

tr = i18n.tr


class LoginWindow(QWidget):
    logged_in = Signal(object)          # Session
    guest = Signal()

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        top = QHBoxLayout(); top.addStretch()
        b = button(tr("as_guest"), self.guest.emit, "link"); top.addWidget(b)
        lay.addLayout(top); lay.addStretch()
        panel = QFrame(); panel.setObjectName("glass"); panel.setFixedWidth(380)
        p = QVBoxLayout(panel); p.setContentsMargins(26, 22, 26, 22); p.setSpacing(12)
        t = QLabel(tr("login_title")); t.setStyleSheet("font-size: 26px;"); t.setAlignment(Qt.AlignmentFlag.AlignCenter); p.addWidget(t)
        self.login = QLineEdit(); self.login.setPlaceholderText(tr("login_ph"))
        self.password = QLineEdit(); self.password.setPlaceholderText(tr("password_ph")); self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.login.returnPressed.connect(self.password.setFocus); self.password.returnPressed.connect(self.submit)
        p.addWidget(self.login); p.addWidget(self.password)
        self.err = QLabel(); self.err.setObjectName("error"); self.err.setWordWrap(True); self.err.setAlignment(Qt.AlignmentFlag.AlignCenter); self.err.hide()
        p.addWidget(self.err)
        p.addWidget(button(tr("sign_in"), self.submit, "primary"))
        links = QHBoxLayout()
        links.addWidget(button(tr("register"), self.register, "link")); links.addWidget(button(tr("forgot"), self.forgot, "link"))
        p.addLayout(links)
        row = QHBoxLayout(); row.addStretch(); row.addWidget(panel); row.addStretch()
        lay.addLayout(row); lay.addStretch()

    def reset(self):
        self.password.clear(); self.err.hide()

    def submit(self):
        res = auth.login(self.login.text(), self.password.text())
        if res.state == "ok":
            self._finish(auth.open_session_no_2fa(res.user))
        elif res.state == "totp_required":
            s = TotpDialog(res.user, self).run()
            if s:
                self._finish(s)
            else:
                self._error(tr("err_totp"))
        elif res.state == "totp_setup_required":
            s = EnrollDialog(res.user, self, mandatory=True).run()
            if s:
                self._finish(s)
        else:
            self._error(tr(res.message, minutes=res.minutes_left))

    def _finish(self, session):
        self.password.clear(); self.err.hide()
        if session.user["must_change_password"]:
            from gui.pages import PasswordDialog
            while session.user["must_change_password"]:
                d = PasswordDialog(session.user, forced=True, parent=self)
                if d.exec():
                    session.user["must_change_password"] = 0
        self.logged_in.emit(session)

    def _error(self, text):
        self.err.setText(text); self.err.show()
        set_error(self.password, True)
        self.password.textChanged.connect(lambda: set_error(self.password, False))

    def register(self):
        RegisterDialog(self).exec()

    def forgot(self):
        show_info(self, tr("forgot_text"))


class TotpDialog(QDialog):
    def __init__(self, user, parent=None):
        super().__init__(parent)
        self.user, self.session = user, None
        self.setWindowTitle(tr("totp_title")); self.setMinimumWidth(400)
        lay = QVBoxLayout(self)
        lay.addWidget(hint_label(tr("totp_prompt")))
        self.code = QLineEdit(); self.code.setPlaceholderText("123456  /  ABCD-EFGH"); self.code.returnPressed.connect(self.check)
        lay.addWidget(self.code)
        self.err = QLabel(); self.err.setObjectName("error"); lay.addWidget(self.err)
        row = QHBoxLayout(); row.addStretch()
        row.addWidget(button(tr("cancel"), self.reject)); row.addWidget(button(tr("ok"), self.check, "primary")); lay.addLayout(row)

    def check(self):
        s = auth.complete_totp(self.user["id"], self.code.text())
        if s:
            self.session = s; self.accept()
        else:
            self.err.setText(tr("err_totp")); set_error(self.code, True)

    def run(self):
        return self.session if self.exec() else None


class BackupCodesDialog(QDialog):
    def __init__(self, codes, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("backup_codes")); self.setMinimumWidth(360)
        lay = QVBoxLayout(self)
        lay.addWidget(hint_label(tr("backup_hint")))
        box = QPlainTextEdit("\n".join(codes)); box.setReadOnly(True); box.setFixedHeight(190)
        box.setStyleSheet("font-family: monospace; font-size: 16px;")
        lay.addWidget(box)
        row = QHBoxLayout()
        row.addWidget(button("Copy" if i18n.language() == "en" else "Скопировать", lambda: QGuiApplication.clipboard().setText("\n".join(codes))))
        row.addStretch(); row.addWidget(button(tr("close"), self.accept, "primary")); lay.addLayout(row)


class EnrollDialog(QDialog):

    def __init__(self, user, parent=None, mandatory=False):
        super().__init__(parent)
        self.user, self.session, self.mandatory = user, None, mandatory
        self.setWindowTitle(tr("totp_title")); self.setMinimumWidth(460)
        self.secret, uri = auth.totp_enroll_begin(user["id"])
        lay = QVBoxLayout(self)
        if mandatory:
            lay.addWidget(hint_label(tr("admin_2fa_required")))
        lay.addWidget(hint_label(tr("totp_setup")))
        qr = QLabel(); qr.setPixmap(qr_pixmap(uri, 190)); qr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        qr.setStyleSheet("background: white; border-radius: 8px; padding: 6px;")
        lay.addWidget(qr)
        key = QLabel(f"{tr('totp_secret')}: {self.secret}"); key.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        key.setAlignment(Qt.AlignmentFlag.AlignCenter); lay.addWidget(key)
        self.code = QLineEdit(); self.code.setPlaceholderText("123456"); self.code.returnPressed.connect(self.confirm); lay.addWidget(self.code)
        self.err = QLabel(); self.err.setObjectName("error"); lay.addWidget(self.err)
        row = QHBoxLayout(); row.addStretch()
        if not mandatory:
            row.addWidget(button(tr("cancel"), self.reject))
        row.addWidget(button(tr("ok"), self.confirm, "primary")); lay.addLayout(row)

    def confirm(self):
        s, codes = auth.totp_enroll_confirm(self.user["id"], self.code.text())
        if not s:
            self.err.setText(tr("err_totp")); set_error(self.code, True); return
        self.session = s
        BackupCodesDialog(codes, self).exec()
        self.accept()

    def run(self):
        return self.session if self.exec() else None


class RegisterDialog(QDialog):
    FIELDS = [("login", "login_ph", False), ("password", "password_ph", True), ("first", None, False), ("last", None, False),
              ("email", None, False), ("phone", None, False)]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("register")); self.setMinimumWidth(380)
        ru = i18n.language() == "ru"
        labels = {"login": "Логин" if ru else "Login", "password": "Пароль (≥ 8, буква и цифра)" if ru else "Password (≥ 8, letter + digit)",
                  "first": "Имя" if ru else "First name", "last": "Фамилия" if ru else "Last name", "email": "E-mail",
                  "phone": "Телефон (необязательно)" if ru else "Phone (optional)"}
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.w = {}
        for k, _, pw in self.FIELDS:
            e = QLineEdit()
            if pw:
                e.setEchoMode(QLineEdit.EchoMode.Password)
            e.textChanged.connect(self.live)
            self.w[k] = e; form.addRow(labels[k], e)
        lay.addLayout(form)
        self.err = QLabel(); self.err.setObjectName("error"); self.err.setWordWrap(True); lay.addWidget(self.err)
        row = QHBoxLayout(); row.addStretch()
        row.addWidget(button(tr("cancel"), self.reject)); row.addWidget(button(tr("register"), self.save, "primary")); lay.addLayout(row)

    def live(self):
        from core import security
        pe = security.password_errors(self.w["password"].text()) if self.w["password"].text() else []
        set_error(self.w["password"], bool(pe), "\n".join(err_text(e) for e in pe))

    def save(self):
        v = {k: w.text() for k, w in self.w.items()}
        errs = auth.register_tourist(v["login"], v["password"], v["first"], v["last"], v["email"], v["phone"] or None)
        if errs:
            self.err.setText("\n".join(err_text(e) for e in errs)); return
        show_info(self, tr("register") + ": OK")
        self.accept()
