from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTabWidget, QVBoxLayout, QWidget)

import dbconnect as db
from core import catalog, i18n, states
from core.entities import ENTITIES
from core.repo import Repo
from gui import extras
from gui.entity_page import EntityPage
from gui.forms import EntityDialog
from gui.tourist import (DIFF_RGB, STATUS_TEXT, CardGrid, ElidedLabel, TourDetails, card_frame, chip, rating_text, scroll_of, stars_text)
from gui.visuals import PhotoLabel
from gui.widgets import button, clear_layout, confirm, hint_label

tr = i18n.tr
ru = lambda: i18n.language() == "ru"        


def _hero(ctx, placeholder, on_search, extra_button=None):
    hero = QFrame(); hero.setObjectName("glass")
    hl = QVBoxLayout(hero); hl.setContentsMargins(20, 14, 20, 14)
    h = QLabel(tr("hello_guide", name=ctx.user["first_name"])); h.setStyleSheet("font-size: 24px;"); hl.addWidget(h)
    row = QHBoxLayout()
    edit = QLineEdit(); edit.setPlaceholderText(placeholder); edit.returnPressed.connect(on_search)
    row.addWidget(edit, 1); row.addWidget(button(tr("find"), on_search, "primary"))
    if extra_button is not None:
        row.addWidget(extra_button)
    hl.addLayout(row)
    return hero, edit, hl


def _chips(layout, labels, on_change):
    group = QButtonGroup(); group.setExclusive(True)
    row = QHBoxLayout()
    for i, (text, _) in enumerate(labels):
        b = QPushButton(text); b.setCheckable(True); b.setProperty("compact", "true"); b.setChecked(i == 0)
        b.clicked.connect(on_change); group.addButton(b, i); row.addWidget(b)
    row.addStretch(); layout.addLayout(row)
    return group


# мои туры
class GuideHome(CardGrid, QWidget):
    CARD_W = 440                                           # минимальная ширина карточки: кнопки и фото всегда помещаются
    FILTERS = [(None), "Новый", "В работе", "Завершён", "Отменён"]

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.guide_id = catalog.guide_id_of_user(ctx.user["id"])
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(10)
        hero, self.edit, hl = _hero(ctx, "Название тура или маршрута" if ru() else "Tour or route name", self.reload,
                                    button(tr("new_tour"), self.new_tour, "primary", min_width=150))
        self.group = _chips(hl, [(tr("all") if f is None else i18n.tr_value(f), f) for f in self.FILTERS], self.reload)
        lay.addWidget(hero)
        self.grid_box = QWidget(); self.grid = QGridLayout(self.grid_box); self.grid.setContentsMargins(0, 0, 0, 0); self.grid.setSpacing(12)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignTop)
        lay.addWidget(scroll_of(self.grid_box), 1)
        self.reload()

    # данные
    def reload(self):
        clear_layout(self.grid)
        self.cards = []
        if not self.guide_id:
            self.grid.addWidget(hint_label("Профиль гида не найден. Обратитесь к администратору." if ru() else "Guide profile not found. Contact an administrator.")); return
        level = self.FILTERS[max(self.group.checkedId(), 0)]
        flt = [{"field": "status", "op": "=", "value": level}] if level else []
        try:
            rows, _ = Repo("tour", self.ctx.user).list(filters=flt, search=self.edit.text().strip() or None, sort=[("start_date", "desc")], size=100)
        except Exception as e:                           
            self.ctx.toast(tr("err_offline"), str(e), "error"); return
        self.cards = [self._card(r) for r in rows]
        self.relayout(force=True)
        if not rows:
            self.grid.addWidget(hint_label(tr("no_tours")), 0, 0)

    def _card(self, r):
        f = card_frame(); f.setMinimumWidth(self.CARD_W); f.setFixedHeight(284)
        outer = QVBoxLayout(f); outer.setContentsMargins(12, 12, 14, 12); outer.setSpacing(8)
        top_row = QHBoxLayout(); top_row.setSpacing(14)
        top_row.addWidget(PhotoLabel("tour", r["id"], r["name"], 130, 130), 0, Qt.AlignmentFlag.AlignTop)
        v = QVBoxLayout(); v.setSpacing(4)
        top = QHBoxLayout(); top.setSpacing(6)
        key, rgb, a = STATUS_TEXT[r["status"]]
        top.addWidget(chip(i18n.tr_value(r["status"]), rgb, a))
        top.addWidget(chip(tr("st_published") if r["is_published"] else tr("st_draft")))
        top.addWidget(chip(i18n.tr_value(r["difficulty"]), DIFF_RGB.get(r["difficulty"], "255,255,255"), 0.35))
        top.addStretch(); v.addLayout(top)
        t = QLabel(r["name"]); t.setStyleSheet("font-size: 17px;"); t.setWordWrap(True); t.setMaximumHeight(2 * t.fontMetrics().lineSpacing() + 12); v.addWidget(t)
        v.addWidget(ElidedLabel(r["route"]))
        taken = int(r["total_seats"]) - int(r["free_seats"])
        v.addWidget(QLabel(f"{i18n.fmt_date(r['start_date'])} – {i18n.fmt_date(r['end_date'])}"))
        v.addWidget(QLabel(tr("seats_taken", taken=taken, total=r["total_seats"])))
        v.addStretch()
        top_row.addLayout(v, 1); outer.addLayout(top_row, 1)
        nxt = states.next_states("tour", r["status"])
        row1 = QHBoxLayout(); row1.setSpacing(8)
        row1.addWidget(button(tr("details"), lambda r=r: self.details(r), min_height=44))
        row1.addWidget(button(tr("change"), lambda r=r: self.edit_tour(r), min_height=44))
        pub = button(tr("unpublish") if r["is_published"] else tr("publish"), lambda r=r: self.toggle_publish(r), min_height=44); pub.setEnabled(r["status"] != "Отменён")
        row1.addWidget(pub); row1.addStretch(); outer.addLayout(row1)
        row2 = QHBoxLayout(); row2.setSpacing(8)
        if "Завершён" in nxt:
            row2.addWidget(button(tr("finish_tour"), lambda r=r: self.change(r, "Завершён"), "primary", min_width=160, min_height=44))
        if "Отменён" in nxt:
            row2.addWidget(button(tr("cancel_tour"), lambda r=r: self.cancel(r), "danger", min_width=150, min_height=44))
        row2.addStretch(); outer.addLayout(row2)
        return f

    # действия
    def details(self, r):
        TourDetails(self.ctx, r, self).exec()
        self.reload()                                    # фото могли поменять

    def change(self, r, new):
        extras._guard(self, lambda: states.change_tour(self.ctx.user, r["id"], new), i18n.tr_value(new))

    def cancel(self, r):
        if confirm(self, tr("confirm_cancel_tour")):
            self.change(r, "Отменён")

    def toggle_publish(self, r):
        extras._guard(self, lambda: Repo("tour", self.ctx.user).set_published(r["id"], not r["is_published"]), tr("unpublish") if r["is_published"] else tr("publish"))

    def _own_guide_lookup(self):
        me = catalog.guide_info(self.guide_id)
        return {"guide_id": [(self.guide_id, f"{me['last_name']} {me['first_name']}")]}

    def new_tour(self):
        if not self.guide_id:
            return
        repo = Repo("tour", self.ctx.user)
        d = EntityDialog(ENTITIES["tour"], lambda data: repo.create(data), None, self, lookups=self._own_guide_lookup())
        if d.exec():
            self.ctx.toast(tr("new_tour"), f"#{d.result_id}", "ok"); self.reload()

    def edit_tour(self, r):
        repo = Repo("tour", self.ctx.user)
        row = repo.get(r["id"])
        if not row:
            return
        d = EntityDialog(ENTITIES["tour"], lambda data: (repo.update(r["id"], data), r["id"])[1], row, self, lookups=self._own_guide_lookup())
        if d.exec():
            self.ctx.toast(tr("change"), f"#{r['id']}", "ok"); self.reload()


# заявки (бронирования)
class GuideBookings(QWidget):
    FILTERS = [(None), "Новый", "В работе", "Завершён", "Отменён"]
    NAMES = ["all", "bk_new", "bk_work", "bk_done", "bk_cancel"]

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(10)
        hero, self.edit, hl = _hero(ctx, "Тур или имя туриста" if ru() else "Tour or tourist name", self.reload,
                                    button(tr("new_booking"), self.new_booking, "primary", min_width=190))
        self.group = _chips(hl, [(tr(n), f) for n, f in zip(self.NAMES, self.FILTERS)], self.reload)
        lay.addWidget(hero)
        self.box = QWidget(); self.vl = QVBoxLayout(self.box); self.vl.setContentsMargins(0, 0, 0, 0); self.vl.setSpacing(10); self.vl.setAlignment(Qt.AlignmentFlag.AlignTop)
        lay.addWidget(scroll_of(self.box), 1)
        self.reload()

    def reload(self):
        clear_layout(self.vl)
        st = self.FILTERS[max(self.group.checkedId(), 0)]
        try:
            rows, _ = Repo("booking", self.ctx.user).list(filters=[{"field": "status", "op": "=", "value": st}] if st else [],
                                                          search=self.edit.text().strip() or None, sort=[("booking_date", "desc")], size=100)
        except Exception as e:                        
            self.ctx.toast(tr("err_offline"), str(e), "error"); return
        for r in rows:
            self.vl.addWidget(self._card(r))
        if not rows:
            self.vl.addWidget(hint_label(tr("no_bookings")))

    def _card(self, r):
        f = card_frame()
        g = QVBoxLayout(f); g.setContentsMargins(16, 10, 16, 10); g.setSpacing(5)
        head = QHBoxLayout()
        t = QLabel(r["tourist"]); t.setStyleSheet("font-size: 16px;"); head.addWidget(t, 1)
        key, rgb, a = STATUS_TEXT[r["status"]]
        head.addWidget(chip(tr(key), rgb, a)); g.addLayout(head)
        g.addWidget(QLabel(r["tour"]))
        g.addWidget(hint_label(f"{tr('people')}: {r['people_count']}   ·   {tr('booked_on')}: {i18n.fmt_datetime(r['booking_date'])}"))
        row = QHBoxLayout(); row.setSpacing(8); row.addStretch()
        nxt = states.next_states("booking", r["status"])
        if r["status"] == "Новый" and "В работе" in nxt:
            row.addWidget(button(tr("confirm_booking"), lambda r=r: self.change(r, "В работе"), "primary", min_width=150))
        if r["status"] == "В работе" and "Завершён" in nxt:
            row.addWidget(button(tr("finish_booking"), lambda r=r: self.change(r, "Завершён"), "primary", min_width=150))
        if "Отменён" in nxt:
            row.addWidget(button(tr("cancel_booking"), lambda r=r: self.cancel(r), "danger", min_width=190))
        g.addLayout(row)
        return f

    def change(self, r, new):
        extras._guard(self, lambda: states.change_booking(self.ctx.user, r["id"], new), i18n.tr_value(new))

    def cancel(self, r):
        if confirm(self, "Отменить бронирование?" if ru() else "Cancel this booking?"):
            self.change(r, "Отменён")

    def new_booking(self):
        if extras.booking_dialog(self.ctx, self):
            self.reload()


# отзывы о моих турах
class GuideReviews(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0)
        self.head = QLabel(); self.head.setStyleSheet("font-size: 18px;"); lay.addWidget(self.head)
        self.box = QWidget(); self.vl = QVBoxLayout(self.box); self.vl.setContentsMargins(0, 0, 0, 0); self.vl.setSpacing(10); self.vl.setAlignment(Qt.AlignmentFlag.AlignTop)
        lay.addWidget(scroll_of(self.box), 1)
        self.reload()

    def reload(self):
        clear_layout(self.vl)
        gid = catalog.guide_id_of_user(self.ctx.user["id"])
        info = catalog.guide_info(gid) if gid else None
        self.head.setText(f"{tr('rating')}: <span style='color:#ffd76a'>{stars_text(info['rating'])}</span> {rating_text(info['rating'])}" if info else "")
        self.head.setTextFormat(Qt.TextFormat.RichText)
        rows = db.query("SELECT r.rating, r.comment, r.review_date, r.status, r.is_published, r.reject_reason, t.name AS tour, u.first_name, u.last_name "
                        "FROM review r JOIN booking b ON b.id=r.booking_id JOIN tour t ON t.id=b.tour_id JOIN guide g ON g.id=t.guide_id "
                        "JOIN tourist ts ON ts.id=b.tourist_id JOIN app_user u ON u.id=ts.user_id "
                        "WHERE g.user_id=%s AND r.deleted_at IS NULL ORDER BY r.review_date DESC LIMIT 100", (self.ctx.user["id"],))
        if not rows:
            self.vl.addWidget(hint_label(tr("reviews_empty_guide")))
        for x in rows:
            f = card_frame(); g = QVBoxLayout(f); g.setContentsMargins(16, 10, 16, 10)
            head = QHBoxLayout()
            l = QLabel(f"<span style='color:#ffd76a; font-size:18px'>{stars_text(x['rating'])}</span>   {x['tour']}"); l.setTextFormat(Qt.TextFormat.RichText); head.addWidget(l, 1)
            if x["is_published"]:
                head.addWidget(chip(tr("mod_published"), "120,220,140", 0.35))
            elif x["status"] == "Завершён":
                head.addWidget(chip(tr("mod_rejected"), "240,110,100", 0.35))
            else:
                head.addWidget(chip(tr("mod_pending")))
            g.addLayout(head)
            c = QLabel(x["comment"]); c.setWordWrap(True); g.addWidget(c)
            if x["reject_reason"] and not x["is_published"]:
                g.addWidget(hint_label(f"{tr('reason')}: {x['reject_reason']}"))
            g.addWidget(hint_label(f"{x['first_name']} {x['last_name'][:1]}.  ·  {i18n.fmt_date(x['review_date'])}"))
            self.vl.addWidget(f)


# таблицы (полный доступ к данным)
class GuideTools(QWidget):
    KEYS = ("tour", "booking", "tourist", "route", "equipment")

    def __init__(self, ctx):
        super().__init__()
        lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0)
        tabs = QTabWidget(); lay.addWidget(tabs)
        for k in self.KEYS:
            pg = EntityPage(k, ctx); pg.crumbs = False
            tabs.addTab(pg, tr("nav_" + k))
