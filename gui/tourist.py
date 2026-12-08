from datetime import date

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QButtonGroup, QDialog, QFrame, QGridLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QPlainTextEdit,
                               QPushButton, QScrollArea, QSizePolicy, QSpinBox, QVBoxLayout, QWidget)

import dbconnect as db
from core import catalog, i18n, states
from core.repo import Repo
from core.states import StateError
from gui.forms import err_text
from gui.visuals import MapDialog, MapView, PhotoControls, PhotoLabel, WeatherBox
from gui.widgets import button, clear_layout, confirm, hint_label, show_error, show_info

tr = i18n.tr
ru = lambda: i18n.language() == "ru"           
DIFF_RGB = {"Низкая": "120,220,140", "Средняя": "240,215,110", "Высокая": "245,160,100", "Очень высокая": "240,110,100"}
STATUS_TEXT = {"Новый": ("st_new", "255,255,255", 0.22), "В работе": ("st_work", "120,220,140", 0.35),
               "Завершён": ("st_done", "150,190,255", 0.35), "Отменён": ("st_cancel", "240,110,100", 0.35)}


def chip(text, rgb="255,255,255", alpha=0.22):
    lb = QLabel(text)
    lb.setStyleSheet(f"background: rgba({rgb},{alpha}); border-radius: 10px; padding: 2px 10px; font-size: 12px;")
    lb.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
    return lb


def stars_text(n):
    n = int(round(float(n or 0)))
    return "★" * n + "☆" * (5 - n)


def grid_height(grid, cols):
    items = [grid.itemAt(i).widget() for i in range(grid.count()) if grid.itemAt(i).widget() is not None]
    rows = [items[i:i + cols] for i in range(0, len(items), cols)]
    return sum(max(w.sizeHint().height() for w in r) for r in rows) + grid.verticalSpacing() * max(len(rows) - 1, 0) + 10


def fit_cols(width, card_w, spacing=12):
    return max(1, (int(width) + spacing) // (card_w + spacing))


def place_cards(grid, cards, cols):
    for w in cards:
        grid.removeWidget(w)
    for c in range(16):
        grid.setColumnStretch(c, 0)
    for i, w in enumerate(cards):
        grid.addWidget(w, i // cols, i % cols, Qt.AlignmentFlag.AlignTop)       # по горизонтали карточка заполняет свою колонку
    for c in range(cols):
        grid.setColumnStretch(c, 1)                      # колонки делят всю ширину блока поровну


class CardGrid:
    CARD_W = 400
    _cols, cards = None, ()

    def relayout(self, force=False):
        cols = min(fit_cols(self.width() - 12, self.CARD_W), max(1, len(self.cards)))    # одна карточка — на всю ширину блока
        if force or cols != self._cols:
            self._cols = cols
            place_cards(self.grid, self.cards, cols)
            self.grid_box.setMinimumHeight(grid_height(self.grid, cols))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.relayout()


class ElidedLabel(QLabel):

    def __init__(self, text, name="hint"):
        super().__init__(text)
        self._full = text
        self.setObjectName(name); self.setToolTip(text)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred); self.setMinimumWidth(10)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.setText(self.fontMetrics().elidedText(self._full, Qt.TextElideMode.ElideRight, max(self.width(), 10)))


def rating_text(n):
    n = float(n or 0)
    return f"{n:.1f}" if n > 0 else tr("no_rating")


def card_frame(height=None):
    f = QFrame(); f.setObjectName("glass")
    if height:
        f.setFixedHeight(height)
    return f


class StarRating(QWidget):
    changed = Signal(int)

    def __init__(self, value=5):
        super().__init__()
        self._v = value
        lay = QHBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(2)
        self.btns = []
        for i in range(1, 6):
            b = QPushButton("★"); b.setCursor(Qt.CursorShape.PointingHandCursor); b.setFlat(True)
            b.clicked.connect(lambda _=False, i=i: self.set(i))
            lay.addWidget(b); self.btns.append(b)
        lay.addStretch()
        self.set(value)

    def set(self, v):
        self._v = v
        for i, b in enumerate(self.btns, 1):
            b.setStyleSheet("QPushButton { background: transparent; border: none; font-size: 30px; padding: 0 2px; "
                            f"color: {'#ffd76a' if i <= v else 'rgba(255,255,255,0.35)'}; }}")
        self.changed.emit(v)

    def value(self):
        return self._v


def scroll_of(content: QWidget):
    sa = QScrollArea(); sa.setWidgetResizable(True); sa.setFrameShape(QFrame.Shape.NoFrame)
    content.setObjectName("Transparent"); sa.setWidget(content)
    return sa


# бронирование
class Stepper(QWidget):
    changed = Signal(int)

    def __init__(self, lo=1, hi=10, value=1):
        super().__init__()
        self.lo, self.hi, self._v = lo, max(lo, hi), value
        row = QHBoxLayout(self); row.setContentsMargins(0, 0, 0, 0)
        self.minus = button("−", lambda: self.setValue(self._v - 1)); self.plus = button("+", lambda: self.setValue(self._v + 1))
        for b in (self.minus, self.plus):
            b.setFixedWidth(42)
        self.num = QLabel(str(value)); self.num.setAlignment(Qt.AlignmentFlag.AlignCenter); self.num.setFixedWidth(56)
        self.num.setStyleSheet("font-size: 22px;")
        row.addWidget(self.minus); row.addWidget(self.num); row.addWidget(self.plus)

    def value(self):
        return self._v

    def setValue(self, v):
        self._v = max(self.lo, min(self.hi, int(v)))
        self.num.setText(str(self._v)); self.changed.emit(self._v)


class BookingDialog(QDialog):
    def __init__(self, ctx, r, parent=None):
        super().__init__(parent)
        self.ctx, self.r, self.booking_id = ctx, r, None
        self.setWindowTitle(tr("book")); self.setMinimumWidth(440)
        lay = QVBoxLayout(self); lay.setSpacing(10)
        t = QLabel(r["name"]); t.setStyleSheet("font-size: 20px;"); t.setWordWrap(True); lay.addWidget(t)
        lay.addWidget(QLabel(f"{tr('route_lbl')}: {r['route']}"))
        lay.addWidget(QLabel(f"{tr('dates_lbl')}: {i18n.fmt_date(r['start_date'])} – {i18n.fmt_date(r['end_date'])}"))
        lay.addWidget(QLabel(f"{tr('guide_lbl')}: {r['guide']}  {stars_text(r['guide_rating'])}"))
        lay.addWidget(hint_label(tr("free_seats", n=r["free_seats"])))
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("people") + ":"))
        self.spin = Stepper(1, int(r["free_seats"]))
        row.addWidget(self.spin); row.addStretch()
        lay.addLayout(row)
        self.err = QLabel(); self.err.setObjectName("error"); self.err.setWordWrap(True); lay.addWidget(self.err)
        row = QHBoxLayout(); row.addStretch()
        row.addWidget(button(tr("cancel"), self.reject)); row.addWidget(button(tr("book"), self.confirm, "primary"))
        lay.addLayout(row)

    def confirm(self):
        try:
            self.booking_id = states.create_booking(self.ctx.user, self.r["id"], self.spin.value())
            self.accept()
        except StateError as e:
            self.err.setText(err_text(e.key, e.params))
        except Exception as e:                       
            self.err.setText(tr("err_db", e=e))


class TourDetails(QDialog):

    def __init__(self, ctx, r, parent=None):
        super().__init__(parent)
        self.ctx, self.want_book = ctx, False
        i = catalog.tour_info(r["id"])
        if not i:
            i = {**r, "rivers": [], "equipment": [], "route_id": r.get("_route_id"), "guide_id": r.get("_guide_id"), "qualification": ""}
        self.r = i
        self.setWindowTitle(i["name"]); self.setMinimumSize(640, 420)
        outer = QVBoxLayout(self)
        body = QWidget(); lay = QVBoxLayout(body); lay.setSpacing(10); lay.setContentsMargins(0, 0, 8, 0)
        # шапка: фото + основные сведения
        head = QHBoxLayout(); head.setSpacing(14)
        left = QVBoxLayout()
        self.photo = PhotoLabel("tour", i["id"], i["name"], 230, 160); left.addWidget(self.photo); left.addStretch()
        head.addLayout(left)
        info = QVBoxLayout(); info.setSpacing(5)
        t = QLabel(i["name"]); t.setStyleSheet("font-size: 22px;"); t.setWordWrap(True); info.addWidget(t)
        chips = QHBoxLayout(); chips.setSpacing(6)
        chips.addWidget(chip(i18n.tr_value(i["difficulty"]), DIFF_RGB.get(i["difficulty"], "255,255,255"), 0.35))
        chips.addWidget(chip(tr("free_seats", n=i["free_seats"])))
        if ctx.role in ("guide", "admin"):
            key, rgb, a_ = STATUS_TEXT.get(i["status"], STATUS_TEXT["Новый"]); chips.addWidget(chip(i18n.tr_value(i["status"]), rgb, a_))
            chips.addWidget(chip(tr("st_published") if i["is_published"] else tr("st_draft")))
        chips.addStretch(); info.addLayout(chips)
        eq = ", ".join(f"{x['name']} × {x['quantity']}" for x in i["equipment"]) or "—"
        for lbl, val in ((tr("route_lbl"), f"{i['route']} ({i18n.fmt_number(i['length_km'], 1)} {'км' if ru() else 'km'})"), (tr("rivers"), ", ".join(i["rivers"]) or "—"),
                         (tr("dates_lbl"), f"{i18n.fmt_date(i['start_date'])} – {i18n.fmt_date(i['end_date'])}"), (tr("equipment"), eq)):
            lb = QLabel(f"<b>{lbl}:</b> {val}"); lb.setWordWrap(True); info.addWidget(lb)
        info.addStretch(); head.addLayout(info, 1)
        lay.addLayout(head)
        lay.addWidget(PhotoControls(ctx, "tour", i["id"], self.photo))
        # гид
        gf = QFrame(); gf.setObjectName("glass"); gl = QHBoxLayout(gf); gl.setContentsMargins(12, 10, 12, 10)
        gl.addWidget(PhotoLabel("guide", i["guide_id"], i["guide"], 56, 56))
        gt = QVBoxLayout(); gt.setSpacing(1)
        gn = QLabel(f"<b>{i['guide']}</b>"); gt.addWidget(gn)
        gt.addWidget(hint_label(f"{i.get('qualification') or ''}"))
        stars = QLabel(f"<span style='color:#ffd76a'>{stars_text(i['guide_rating'])}</span>  {rating_text(i['guide_rating'])}"); stars.setTextFormat(Qt.TextFormat.RichText); gt.addWidget(stars)
        gl.addLayout(gt, 1)
        lay.addWidget(gf)
        # погода и карта (из внешних API, в фоне)
        self.weather = WeatherBox(); lay.addWidget(self.weather); self.weather.load(i["id"])
        mrow = QHBoxLayout(); mt = QLabel(tr("map")); mt.setStyleSheet("font-size: 16px;"); mrow.addWidget(mt); mrow.addStretch()
        mrow.addWidget(button(tr("map_expand"), self.expand_map)); lay.addLayout(mrow)
        self.map = MapView(480, 300, fluid=True); lay.addWidget(self.map); self.map.load(i["route_id"])
        self.map.expand_requested.connect(self.expand_map)
        sa = QScrollArea(); sa.setWidgetResizable(True); sa.setFrameShape(QFrame.Shape.NoFrame); body.setObjectName("Transparent"); sa.setWidget(body)
        outer.addWidget(sa, 1)
        row = QHBoxLayout(); row.addStretch()
        row.addWidget(button(tr("close"), self.reject))
        if ctx.role in ("tourist", "guest"):
            b = button(tr("book"), self.book, "primary"); b.setEnabled(int(i["free_seats"]) > 0 and i["status"] in ("Новый", "В работе")); row.addWidget(b)
        outer.addLayout(row)
        body.adjustSize()                                # высота окна — по содержимому, без пустого места перед «Закрыть»
        scr = self.screen().availableGeometry() if self.screen() else None        # окно подстраивается и под большой, и под маленький экран
        self.resize(min(860, int(scr.width() * 0.9)) if scr else 760, min(body.sizeHint().height() + 70, int(scr.height() * 0.9)) if scr else 820)

    def expand_map(self):
        MapDialog(self.r["route_id"], f"{tr('map')} — {self.r['route']}", self).exec()

    def book(self):
        self.want_book = True
        self.accept()


class TourCard(QFrame):

    def __init__(self, r, on_details, on_book):
        super().__init__()
        self.setObjectName("glass"); self.setMinimumWidth(400); self.setFixedHeight(234)
        h = QHBoxLayout(self); h.setContentsMargins(12, 12, 14, 12); h.setSpacing(12)
        h.addWidget(PhotoLabel("tour", r["id"], r["name"], 120, 150), 0, Qt.AlignmentFlag.AlignTop)
        v = QVBoxLayout(); v.setSpacing(4)
        top = QHBoxLayout()
        top.addWidget(chip(i18n.tr_value(r["difficulty"]), DIFF_RGB.get(r["difficulty"], "255,255,255"), 0.35))
        free = int(r["free_seats"])
        top.addWidget(chip(tr("free_seats", n=free) if free > 0 else ("Мест нет" if ru() else "Sold out"), "255,255,255" if free > 0 else "240,110,100", 0.22 if free > 0 else 0.4))
        top.addStretch(); v.addLayout(top)
        t = QLabel(r["name"]); t.setStyleSheet("font-size: 17px;"); t.setWordWrap(True); t.setMaximumHeight(2 * t.fontMetrics().lineSpacing() + 12); v.addWidget(t)
        v.addWidget(ElidedLabel(r["route"]))
        v.addWidget(QLabel(f"{i18n.fmt_date(r['start_date'])} – {i18n.fmt_date(r['end_date'])}"))
        g = QHBoxLayout(); g.setSpacing(6)
        g.addWidget(PhotoLabel("guide", r.get("_guide_id"), r["guide"], 24, 24, 12))
        gl = QLabel(f"{r['guide']}  <span style='color:#ffd76a'>{stars_text(r['guide_rating'])}</span>"); gl.setTextFormat(Qt.TextFormat.RichText)
        gl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        g.addWidget(gl, 1); v.addLayout(g)
        v.addStretch()
        row = QHBoxLayout(); row.addStretch()
        row.addWidget(button(tr("details"), on_details, min_height=44))
        b = button(tr("book"), on_book, "primary", min_width=130, min_height=44); b.setEnabled(free > 0); row.addWidget(b)
        v.addLayout(row)
        h.addLayout(v, 1)


# главная туриста
class TouristHome(CardGrid, QWidget):
    LEVELS = [None, "Низкая", "Средняя", "Высокая", "Очень высокая"]
    CARD_W = 400

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(10)
        hero = QFrame(); hero.setObjectName("glass"); hl = QVBoxLayout(hero); hl.setContentsMargins(20, 14, 20, 14)
        h = QLabel(tr("hello", name=ctx.user["first_name"]) if ctx.user else tr("hello_guest")); h.setStyleSheet("font-size: 24px;"); hl.addWidget(h)
        if ctx.user:                                     # у гостя поясняющей строки нет
            hl.addWidget(hint_label(tr("hello_sub")))
        row = QHBoxLayout()
        self.edit = QLineEdit(); self.edit.setPlaceholderText(("Название тура или маршрута" if ru() else "Tour or route name"))
        self.edit.returnPressed.connect(self.reload)
        row.addWidget(self.edit, 1); row.addWidget(button(tr("find"), self.reload, "primary"))
        hl.addLayout(row)
        chips = QHBoxLayout(); chips.addWidget(QLabel(tr("difficulty") + ":"))
        self.group = QButtonGroup(self); self.group.setExclusive(True)
        for lv in self.LEVELS:
            b = QPushButton(tr("any") if lv is None else i18n.tr_value(lv)); b.setCheckable(True); b.setProperty("compact", "true")
            b.setChecked(lv is None); b.clicked.connect(self.reload); self.group.addButton(b); chips.addWidget(b)
        chips.addStretch(); hl.addLayout(chips)
        lay.addWidget(hero)
        self.grid_box = QWidget(); self.grid = QGridLayout(self.grid_box); self.grid.setContentsMargins(0, 0, 0, 0); self.grid.setSpacing(12)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignTop)
        lay.addWidget(scroll_of(self.grid_box), 1)
        self.reload()

    def level(self):
        i = self.group.buttons().index(self.group.checkedButton()) if self.group.checkedButton() else 0
        return self.LEVELS[i]

    def reload(self):
        clear_layout(self.grid)
        flt = [{"field": "difficulty", "op": "=", "value": self.level()}] if self.level() else []
        try:
            rows, _ = Repo("tour", self.ctx.user).list(filters=flt, search=self.edit.text().strip() or None, sort=[("start_date", "asc")], size=100)
        except Exception as e:                        
            self.ctx.toast(tr("err_offline"), str(e), "error"); return
        rows = [r for r in rows if r["status"] in ("Новый", "В работе") and r["end_date"] >= date.today()]
        self.cards = [TourCard(r, lambda r=r: self.details(r), lambda r=r: self.book(r)) for r in rows]
        self.relayout(force=True)
        if not rows:
            self.grid.addWidget(hint_label(tr("no_results")), 0, 0)


    def details(self, r):
        d = TourDetails(self.ctx, r, self)
        if d.exec() and d.want_book:
            self.book(r)

    def book(self, r):
        if self.ctx.role == "guest":                     # гость смотрит, бронирует — после входа
            show_info(self, tr("login_to_book")); self.ctx.relogin(); return
        if self.ctx.role != "tourist":
            return show_error(self, tr("err_denied"))
        d = BookingDialog(self.ctx, r, self)
        if d.exec():
            self.ctx.toast(tr("book"), tr("booking_created"), "ok"); self.reload()


# отзыв
class ReviewDialog(QDialog):
    def __init__(self, ctx, booking_id, tour_name, parent=None):
        super().__init__(parent)
        self.ctx, self.booking_id = ctx, booking_id
        self.setWindowTitle(tr("write_review")); self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        t = QLabel(tour_name); t.setStyleSheet("font-size: 18px;"); t.setWordWrap(True); lay.addWidget(t)
        lay.addWidget(QLabel(tr("your_rating") + ":"))
        self.stars = StarRating(5); lay.addWidget(self.stars)
        lay.addWidget(QLabel(tr("your_comment") + ":"))
        self.text = QPlainTextEdit(); self.text.setFixedHeight(110)
        self.text.setPlaceholderText("Что понравилось? Как работал гид?" if ru() else "What did you like? How was the guide?")
        lay.addWidget(self.text)
        self.err = QLabel(); self.err.setObjectName("error"); self.err.setWordWrap(True); lay.addWidget(self.err)
        row = QHBoxLayout(); row.addStretch()
        row.addWidget(button(tr("cancel"), self.reject)); row.addWidget(button(tr("save"), self.send, "primary")); lay.addLayout(row)

    def send(self):
        if len(self.text.toPlainText().strip()) < 5:
            self.err.setText(("Напишите хотя бы пару слов (от 5 символов)" if ru() else "Please write a few words (5+ characters)")); return
        try:
            states.create_review(self.ctx.user, self.booking_id, self.stars.value(), self.text.toPlainText())
            self.accept()
        except StateError as e:
            self.err.setText(err_text(e.key, e.params))
        except Exception as e:                  
            self.err.setText(tr("err_db", e=e))


# мои поездки
class TripsPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0)
        self.box = QWidget(); self.vl = QVBoxLayout(self.box); self.vl.setSpacing(10); self.vl.setAlignment(Qt.AlignmentFlag.AlignTop)
        lay.addWidget(scroll_of(self.box), 1)
        self.reload()

    def reload(self):
        clear_layout(self.vl)
        rows = db.query(
            "SELECT b.id, b.status, b.people_count, b.booking_date, t.id AS tour_id, t.name, t.start_date, t.end_date, r.name AS route, "
            "CONCAT(gu.first_name,' ',gu.last_name) AS guide, (SELECT COUNT(*) FROM review rv WHERE rv.booking_id=b.id) AS has_review "
            "FROM booking b JOIN tour t ON t.id=b.tour_id JOIN route r ON r.id=t.route_id JOIN guide g ON g.id=t.guide_id "
            "JOIN app_user gu ON gu.id=g.user_id JOIN tourist ts ON ts.id=b.tourist_id WHERE ts.user_id=%s AND b.deleted_at IS NULL "
            "ORDER BY t.start_date DESC", (self.ctx.user["id"],))
        groups = [(tr("upcoming"), [x for x in rows if x["status"] in ("Новый", "В работе")]),
                  (tr("past"), [x for x in rows if x["status"] == "Завершён"]), (tr("cancelled"), [x for x in rows if x["status"] == "Отменён"])]
        if not rows:
            self.vl.addWidget(hint_label(tr("no_trips")))
        for title, items in groups:
            if not items:
                continue
            h = QLabel(title); h.setStyleSheet("font-size: 18px; margin-top: 6px;"); self.vl.addWidget(h)
            for x in items:
                self.vl.addWidget(self.card(x))

    def card(self, x):
        f = card_frame()
        g = QGridLayout(f); g.setContentsMargins(14, 12, 16, 12); g.setHorizontalSpacing(14); g.setVerticalSpacing(6)
        g.addWidget(PhotoLabel("tour", x["tour_id"], x["name"], 120, 92), 0, 0, 4, 1, Qt.AlignmentFlag.AlignTop)
        key, rgb, a = STATUS_TEXT[x["status"]]
        title = QLabel(x["name"]); title.setStyleSheet("font-size: 16px;"); title.setWordWrap(True)
        g.addWidget(title, 0, 1); g.addWidget(chip(tr(key), rgb, a), 0, 2, Qt.AlignmentFlag.AlignRight)
        g.addWidget(QLabel(f"{i18n.fmt_date(x['start_date'])} – {i18n.fmt_date(x['end_date'])}   ·   {tr('people')}: {x['people_count']}"), 1, 1, 1, 2)
        g.addWidget(hint_label(f"{x['route']}  ·  {tr('guide_lbl')}: {x['guide']}"), 2, 1, 1, 2)
        row = QHBoxLayout(); row.setSpacing(8); row.addStretch()
        row.addWidget(button(tr("details"), lambda x=x: self.details(x), min_width=120))
        if x["status"] in ("Новый", "В работе"):
            row.addWidget(button(tr("cancel_booking"), lambda x=x: self.cancel(x), "danger", min_width=190))      # широкая кнопка: надпись не обрезается
        if x["status"] == "Завершён":
            row.addWidget(chip(tr("review_sent")) if x["has_review"] else button(tr("write_review"), lambda x=x: self.review(x), "primary", min_width=190))
        g.addLayout(row, 3, 1, 1, 2)
        g.setColumnStretch(1, 1)
        return f

    def details(self, x):
        TourDetails(self.ctx, {"id": x["tour_id"], "name": x["name"]}, self).exec()

    def cancel(self, x):
        if not confirm(self, ("Отменить бронирование?" if ru() else "Cancel this booking?")):
            return
        try:
            states.change_booking(self.ctx.user, x["id"], "Отменён")
            self.ctx.toast(tr("cancel_booking"), x["name"], "ok"); self.reload()
        except StateError as e:
            show_error(self, err_text(e.key, e.params))

    def review(self, x):
        if ReviewDialog(self.ctx, x["id"], x["name"], self).exec():
            self.ctx.toast(tr("write_review"), tr("review_sent"), "ok"); self.reload()


# отзывы
class TouristReviews(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0)
        if ctx.role == "tourist":
            top = QHBoxLayout(); top.addStretch(); top.addWidget(button(tr("write_review"), self.write, "primary", min_width=180)); lay.addLayout(top)
        self.box = QWidget(); self.vl = QVBoxLayout(self.box); self.vl.setSpacing(10); self.vl.setAlignment(Qt.AlignmentFlag.AlignTop)
        lay.addWidget(scroll_of(self.box), 1)
        self.reload()

    def reload(self):
        clear_layout(self.vl)
        rows = db.query("SELECT r.rating, r.comment, r.review_date, t.name AS tour, u.first_name, u.last_name FROM review r JOIN booking b ON b.id=r.booking_id "
                        "JOIN tour t ON t.id=b.tour_id JOIN tourist ts ON ts.id=b.tourist_id JOIN app_user u ON u.id=ts.user_id "
                        "WHERE r.is_published=1 AND r.deleted_at IS NULL ORDER BY r.review_date DESC LIMIT 60")
        if not rows:
            self.vl.addWidget(hint_label(tr("no_results")))
        for x in rows:
            f = card_frame(); g = QVBoxLayout(f); g.setContentsMargins(16, 10, 16, 10)
            head = QLabel(f"<span style='color:#ffd76a; font-size:18px'>{stars_text(x['rating'])}</span>   {x['tour']}"); head.setTextFormat(Qt.TextFormat.RichText)
            g.addWidget(head)
            c = QLabel(x["comment"]); c.setWordWrap(True); g.addWidget(c)
            g.addWidget(hint_label(f"{x['first_name']} {x['last_name'][:1]}.  ·  {i18n.fmt_date(x['review_date'])}"))
            self.vl.addWidget(f)

    def write(self):
        rows = db.query("SELECT b.id, t.name FROM booking b JOIN tour t ON t.id=b.tour_id JOIN tourist ts ON ts.id=b.tourist_id "
                        "WHERE ts.user_id=%s AND b.status='Завершён' AND b.deleted_at IS NULL AND NOT EXISTS (SELECT 1 FROM review r WHERE r.booking_id=b.id)",
                        (self.ctx.user["id"],))
        if not rows:
            return show_error(self, ("Отзыв можно оставить после завершённой поездки." if ru() else "You can review a tour after the trip is completed."))
        if len(rows) == 1:
            bid, name = rows[0]["id"], rows[0]["name"]
        else:
            names = [r["name"] for r in rows]
            name, ok = QInputDialog.getItem(self, tr("write_review"), tr("nav_trips"), names, 0, False)
            if not ok:
                return
            bid = rows[names.index(name)]["id"]
        if ReviewDialog(self.ctx, bid, name, self).exec():
            self.ctx.toast(tr("write_review"), tr("review_sent"), "ok"); self.reload()


# гиды (турист и гость)
class GuideDialog(QDialog):
    def __init__(self, ctx, g, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"{g['last_name']} {g['first_name']}"); self.setMinimumWidth(520)
        lay = QVBoxLayout(self); lay.setSpacing(10)
        head = QHBoxLayout(); head.setSpacing(14)
        name = f"{g['last_name']} {g['first_name']}"
        self.photo = PhotoLabel("guide", g["id"], name, 150, 150, 10); head.addWidget(self.photo, 0, Qt.AlignmentFlag.AlignTop)
        col = QVBoxLayout(); col.setSpacing(4)
        t = QLabel(name); t.setStyleSheet("font-size: 22px;"); t.setWordWrap(True); col.addWidget(t)
        col.addWidget(QLabel(f"<b>{tr('qualification')}:</b> {g['qualification']}"))
        st = QLabel(f"<span style='color:#ffd76a; font-size:18px'>{stars_text(g['rating'])}</span>  {rating_text(g['rating'])}"); st.setTextFormat(Qt.TextFormat.RichText); col.addWidget(st)
        if ctx.user:
            col.addWidget(QLabel(f"<b>{tr('contacts')}:</b> {g['email']}" + (f", {g['phone']}" if g.get("phone") else "")))
        else:
            col.addWidget(hint_label(tr("contacts_login")))        # контакты не показываем незнакомым посетителям
        col.addStretch(); head.addLayout(col, 1); lay.addLayout(head)
        lay.addWidget(PhotoControls(ctx, "guide", g["id"], self.photo))
        h = QLabel(tr("guide_tours")); h.setStyleSheet("font-size: 16px;"); lay.addWidget(h)
        tours = catalog.guide_upcoming_tours(g["id"])
        if not tours:
            lay.addWidget(hint_label(tr("no_tours")))
        for x in tours:
            lay.addWidget(QLabel(f"• {x['name']}  ({i18n.fmt_date(x['start_date'])} – {i18n.fmt_date(x['end_date'])})"))
        row = QHBoxLayout(); row.addStretch(); row.addWidget(button(tr("close"), self.accept)); lay.addLayout(row)


class GuidesPage(CardGrid, QWidget):
    CARD_W = 400

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(10)
        hero = QFrame(); hero.setObjectName("glass"); hl = QHBoxLayout(hero); hl.setContentsMargins(16, 12, 16, 12)
        self.edit = QLineEdit(); self.edit.setPlaceholderText("Имя гида или квалификация" if ru() else "Guide name or qualification")
        self.edit.returnPressed.connect(self.reload)
        hl.addWidget(self.edit, 1); hl.addWidget(button(tr("find"), self.reload, "primary"))
        lay.addWidget(hero)
        self.grid_box = QWidget(); self.grid = QGridLayout(self.grid_box); self.grid.setContentsMargins(0, 0, 0, 0); self.grid.setSpacing(12); self.grid.setAlignment(Qt.AlignmentFlag.AlignTop)
        lay.addWidget(scroll_of(self.grid_box), 1)
        self.reload()

    def reload(self):
        clear_layout(self.grid)
        try:
            rows, _ = Repo("guide", self.ctx.user).list(search=self.edit.text().strip() or None, sort=[("rating", "desc")], size=60)
        except Exception as e:                  
            self.ctx.toast(tr("err_offline"), str(e), "error"); return
        self.cards = [self._card(g) for g in rows]
        self.relayout(force=True)
        if not rows:
            self.grid.addWidget(hint_label(tr("no_results")), 0, 0)


    def _card(self, g):
        f = card_frame(); f.setMinimumWidth(self.CARD_W); f.setFixedHeight(170)
        h = QHBoxLayout(f); h.setContentsMargins(12, 12, 14, 12); h.setSpacing(12)
        name = f"{g['last_name']} {g['first_name']}"
        h.addWidget(PhotoLabel("guide", g["id"], name, 96, 96, 10), 0, Qt.AlignmentFlag.AlignTop)
        v = QVBoxLayout(); v.setSpacing(4)
        t = QLabel(name); t.setStyleSheet("font-size: 17px;"); t.setWordWrap(True); t.setMaximumHeight(2 * t.fontMetrics().lineSpacing() + 12); v.addWidget(t)
        v.addWidget(ElidedLabel(g["qualification"]))
        st = QLabel(f"<span style='color:#ffd76a'>{stars_text(g['rating'])}</span>  {rating_text(g['rating'])}"); st.setTextFormat(Qt.TextFormat.RichText); v.addWidget(st)
        v.addStretch()
        row = QHBoxLayout(); row.addStretch(); row.addWidget(button(tr("details"), lambda g=g: GuideDialog(self.ctx, g, self).exec(), min_height=44)); v.addLayout(row)
        h.addLayout(v, 1)
        return f
