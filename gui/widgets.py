from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QRect, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QLayout, QMessageBox, QPushButton, QVBoxLayout, QWidget, QWidgetItem)

from core import i18n


def glass(widget_or_layout=None):
    f = QFrame()
    f.setObjectName("glass")
    return f


def title_label(text):
    lb = QLabel(text)
    lb.setObjectName("title")
    return lb


def hint_label(text):
    lb = QLabel(text)
    lb.setObjectName("hint")
    lb.setWordWrap(True)
    return lb


def button(text, slot=None, name=None, tip=None, min_width=None, min_height=None):
    b = QPushButton(text)
    if name:
        b.setObjectName(name)
    b.setMinimumWidth(max(min_width or 0, b.sizeHint().width() + 6))
    b.setMinimumHeight(min_height or 34)
    if tip:
        b.setToolTip(tip)
    if slot:
        b.clicked.connect(lambda _=False: slot())
    return b


def show_error(parent, text):
    QMessageBox.warning(parent, i18n.tr("app_title"), text)


def show_info(parent, text):
    QMessageBox.information(parent, i18n.tr("app_title"), text)


def confirm(parent, text) -> bool:
    box = QMessageBox(QMessageBox.Icon.Question, i18n.tr("app_title"), text, parent=parent)
    yes = box.addButton(i18n.tr("yes"), QMessageBox.ButtonRole.YesRole)
    box.addButton(i18n.tr("no"), QMessageBox.ButtonRole.NoRole)
    box.exec()
    return box.clickedButton() is yes


def set_error(widget, on: bool, tip: str = ""):
    widget.setProperty("error", "true" if on else "false")
    widget.setToolTip(tip if on else "")
    widget.style().unpolish(widget)
    widget.style().polish(widget)


# toast
class Toast(QFrame):
    COLORS = {"info": "rgba(255,255,255,0.30)", "ok": "rgba(120,220,140,0.40)", "error": "rgba(240,110,90,0.55)", "warn": "rgba(240,200,90,0.45)"}

    def __init__(self, parent, title, text="", kind="info", ms=4500):
        super().__init__(parent)
        self.setObjectName("glass")
        self.setStyleSheet(f"QFrame#glass {{ background-color: rgb(34,88,52); border: 1px solid rgba(255,255,255,0.5); border-radius: 8px; }}"
                           f"QLabel {{ background: transparent; }}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(2)
        t = QLabel(title)
        t.setStyleSheet("font-weight: bold;")
        lay.addWidget(t)
        if text:
            b = QLabel(text)
            b.setWordWrap(True)
            b.setStyleSheet("font-size: 12px;")
            lay.addWidget(b)
        bar = QFrame(); bar.setFixedHeight(3); bar.setStyleSheet(f"background: {self.COLORS.get(kind, self.COLORS['info'])}; border-radius: 1px;")
        lay.addWidget(bar)
        self.setFixedWidth(300)
        self.adjustSize()
        self._fx = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._fx)
        self._ms = ms

    def life(self, on_done):
        self.show()
        self.raise_()
        self._timer = QTimer(self)                       # таймер — дочерний объект: исчезает вместе с уведомлением (без обращений к удалённому окну)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(lambda: self._fade(on_done))
        self._timer.start(self._ms)

    def _fade(self, on_done):
        if getattr(self, "_fading", False):              # повторный клик/таймер — уже гаснет
            return
        self._fading = True
        a = QPropertyAnimation(self._fx, b"opacity", self)
        a.setDuration(400); a.setStartValue(1.0); a.setEndValue(0.0)
        a.finished.connect(lambda: (self.hide(), self.deleteLater(), on_done(self)))
        a.start()
        self._anim = a

    def mousePressEvent(self, e):
        self._fade(self._cb) if hasattr(self, "_cb") else self.hide()


class ToastManager:
    def __init__(self, host: QWidget):
        self.host, self.items = host, []

    def show(self, title, text="", kind="info", ms=4500):
        t = Toast(self.host, title, text, kind, ms)
        t._cb = self._remove
        self.items.append(t)
        self._layout()
        t.life(self._remove)

    def _remove(self, t):
        if t in self.items:
            self.items.remove(t)
        self._layout()

    def _layout(self):
        from shiboken6 import isValid
        self.items = [t for t in self.items if isValid(t)]       # окна, удалённые вместе с родителем, пропускаем
        y = self.host.height() - 14
        for t in reversed(self.items):
            t.adjustSize()
            y -= t.height()
            t.move(self.host.width() - t.width() - 16, y)
            y -= 8


# график
class BarChart(QWidget):

    def __init__(self, title="", color="#bfe6b0"):
        super().__init__()
        self.title, self.data, self.color = title, [], QColor(color)
        self.setMinimumSize(260, 190)

    def set_data(self, data):
        self.data = list(data)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        p.setPen(QColor(235, 245, 235))
        f = QFont(self.font()); f.setPointSize(10); f.setBold(True); p.setFont(f)
        p.drawText(QRect(8, 4, w - 16, 22), Qt.AlignmentFlag.AlignLeft, self.title)
        f.setBold(False); f.setPointSize(8); p.setFont(f)
        if not self.data:
            p.drawText(QRect(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, "—")
            return
        mx = max(v for _, v in self.data) or 1
        left, top, bottom = 10, 34, 34
        n = len(self.data)
        bw = max(8, min(46, (w - 2 * left) / n * 0.62))
        step = (w - 2 * left) / n
        plot_h = h - top - bottom
        p.setPen(QPen(QColor(255, 255, 255, 60), 1))
        p.drawLine(left, h - bottom, w - left, h - bottom)
        for i, (lab, val) in enumerate(self.data):
            bh = plot_h * (val / mx)
            x = left + i * step + (step - bw) / 2
            p.setBrush(self.color); p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(int(x), int(h - bottom - bh), int(bw), int(bh), 3, 3)
            p.setPen(QColor(235, 245, 235))
            p.drawText(QRect(int(x - 10), int(h - bottom - bh - 16), int(bw + 20), 14), Qt.AlignmentFlag.AlignCenter, str(int(val) if val == int(val) else round(val, 1)))
            p.drawText(QRect(int(left + i * step), h - bottom + 4, int(step), 26), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap, str(lab))


class FlowLayout(QLayout):

    def __init__(self, hspacing=8, vspacing=6):
        super().__init__()
        self._items, self.hs, self.vs = [], hspacing, vspacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self._items.append(item)

    def insertWidget(self, index, w):
        self.addChildWidget(w)
        self._items.insert(len(self._items) if index < 0 else index, QWidgetItem(w))
        self.invalidate()

    def addStretch(self, *a):
        pass

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return self._lay(QRect(0, 0, w, 0), True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._lay(rect, False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QSize()
        for it in self._items:
            size = size.expandedTo(it.minimumSize())
        return size

    def _lay(self, rect, test):
        x, y, lh = rect.x(), rect.y(), 0
        for it in self._items:
            if it.isEmpty():
                continue
            w = it.sizeHint()
            if x + w.width() > rect.right() + 1 and lh > 0:
                x, y, lh = rect.x(), y + lh + self.vs, 0
            if not test:
                it.setGeometry(QRect(x, y, w.width(), w.height()))
            x += w.width() + self.hs
            lh = max(lh, w.height())
        return y + lh - rect.y()


def clear_layout(layout, keep_last=0):
    while layout.count() > keep_last:
        it = layout.takeAt(0)
        w = it.widget()
        if w is not None:
            w.setParent(None)
            w.deleteLater()
