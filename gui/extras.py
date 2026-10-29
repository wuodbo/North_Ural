from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QHBoxLayout, QInputDialog, QLabel, QListWidget, QListWidgetItem, QMenu, QPushButton,
                               QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout)

import dbconnect as db
from core import geo, i18n, rbac, states
from core.entities import ENTITIES
from core.repo import (ConflictError, lookup, route_rivers, set_route_rivers, set_tour_equipment, tour_equipment)
from core.states import StateError
from gui.forms import EntityDialog, err_text
from gui.widgets import button, hint_label, show_error

tr = i18n.tr


def _row(page):
    if not hasattr(page, "table"):
        return None
    ids = page.selected_ids()
    if len(ids) != 1:
        return None
    return next((r for r in page.model.rows if r["id"] == ids[0]), None)


def _guard(page, fn, ok=None):
    try:
        fn()
        if ok:
            page.ctx.toast(ok, "", "ok")
        page.reload()
    except (StateError, ConflictError) as e:
        show_error(page, err_text(e.key, getattr(e, "params", {})))
    except rbac.PermissionDenied:
        show_error(page, tr("err_denied"))
    except Exception as e:                               
        show_error(page, tr("err_db", e=e))


class StateButton(QPushButton):

    def __init__(self, page, entity, changer):
        super().__init__(("Состояние" if i18n.language() == "ru" else "State") + " ▾")
        self.page, self.entity, self.changer = page, entity, changer
        self.clicked.connect(self._menu)
        self.refresh_state()

    def refresh_state(self):
        self.setEnabled(_row(self.page) is not None)

    def _menu(self):
        r = _row(self.page)
        if not r:
            return
        nxt = states.next_states(self.entity, r["status"])
        if self.page.role == "tourist":
            nxt = [s for s in nxt if s == "Отменён"]
        m = QMenu(self)
        if not nxt:
            m.addAction("—").setEnabled(False)
        for s in nxt:
            m.addAction(f"{i18n.tr_value(r['status'])} → {i18n.tr_value(s)}",
                        lambda s=s: _guard(self.page, lambda: self.changer(self.page.ctx.user, r["id"], s), i18n.tr_value(s)))
        m.exec(self.mapToGlobal(self.rect().bottomLeft()))


class PublishButton(QPushButton):
    def __init__(self, page):
        super().__init__(tr("publish"))
        self.page = page
        self.clicked.connect(self._toggle)
        self.refresh_state()

    def refresh_state(self):
        r = _row(self.page)
        self.setEnabled(r is not None)
        if r is not None:
            self.setText(tr("unpublish") if r.get("is_published") else tr("publish"))

    def _toggle(self):
        r = _row(self.page)
        if r:
            _guard(self.page, lambda: self.page.repo.set_published(r["id"], not r.get("is_published")), self.text())


class ChecklistDialog(QDialog):

    def __init__(self, parent, title, items, checked, with_qty=False):
        super().__init__(parent)
        self.setWindowTitle(title); self.setMinimumSize(380, 420)
        self.with_qty, self.rows = with_qty, []
        lay = QVBoxLayout(self)
        self.list = QListWidget(); lay.addWidget(self.list)
        for id_, label in items:
            it = QListWidgetItem(label); it.setData(Qt.ItemDataRole.UserRole, id_)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked if id_ in checked else Qt.CheckState.Unchecked)
            self.list.addItem(it)
        if with_qty:
            row = QHBoxLayout(); row.addWidget(QLabel("Количество для отмеченных:" if i18n.language() == "ru" else "Quantity for checked:"))
            self.qty = QSpinBox(); self.qty.setRange(1, 999); self.qty.setValue(1); row.addWidget(self.qty); lay.addLayout(row)
        row = QHBoxLayout(); row.addStretch()
        row.addWidget(button(tr("cancel"), self.reject)); row.addWidget(button(tr("save"), self.accept, "primary")); lay.addLayout(row)

    def chosen(self):
        return [self.list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.list.count())
                if self.list.item(i).checkState() == Qt.CheckState.Checked]


def _equipment_button(page):
    def run():
        r = _row(page)
        if not r:
            return
        cur = {x["equipment_id"]: x["quantity"] for x in tour_equipment(r["id"])}
        d = ChecklistDialog(page, tr("nav_equipment"), lookup("equipment"), set(cur), True)
        if d.exec():
            q = d.qty.value()
            _guard(page, lambda: set_tour_equipment(page.ctx.user, r["id"], [(i, cur.get(i, q)) for i in d.chosen()]), tr("save"))
    b = button(tr("nav_equipment") + "…", run)
    b.refresh_state = lambda: b.setEnabled(_row(page) is not None)
    b.setEnabled(False)
    return b


def _rivers_button(page):
    def run():
        r = _row(page)
        if not r:
            return
        d = ChecklistDialog(page, tr("nav_river"), lookup("river"), set(route_rivers(r["id"])))
        if d.exec():
            _guard(page, lambda: set_route_rivers(page.ctx.user, r["id"], d.chosen()), tr("save"))
    b = button(tr("nav_river") + "…", run)
    b.refresh_state = lambda: b.setEnabled(_row(page) is not None)
    b.setEnabled(False)
    return b


def _review_buttons(page):
    def with_row(fn):
        r = _row(page)
        if r:
            fn(r)

    def take(r):
        _guard(page, lambda: states.review_take(page.ctx.user, r["id"]), tr("nav_review"))

    def approve(r):
        _guard(page, lambda: states.review_decide(page.ctx.user, r["id"], True), tr("publish"))

    def reject(r):
        reason, ok = QInputDialog.getText(page, tr("nav_review"), "Причина отклонения:" if i18n.language() == "ru" else "Rejection reason:")
        if ok:
            _guard(page, lambda: states.review_decide(page.ctx.user, r["id"], False, reason), tr("nav_review"))
    out = []
    for text, fn in (("Взять в работу" if i18n.language() == "ru" else "Take in work", take), (tr("publish"), approve),
                     ("Отклонить…" if i18n.language() == "ru" else "Reject…", reject)):
        b = button(text, lambda fn=fn: with_row(fn))
        b.refresh_state = lambda b=b: b.setEnabled(_row(page) is not None)
        b.setEnabled(False)
        out.append(b)
    return out


class RoutePointsDialog(QDialog):

    def __init__(self, page, route_id, route_name):
        super().__init__(page)
        self.page, self.route_id = page, route_id
        self.setWindowTitle(f"{tr('route_points')} — {route_name}"); self.setMinimumSize(560, 420)
        lay = QVBoxLayout(self)
        lay.addWidget(hint_label(tr("pt_hint")))
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels([tr("pt_title"), tr("pt_lat"), tr("pt_lon")])
        self.table.horizontalHeader().setStretchLastSection(True); self.table.setColumnWidth(0, 260); self.table.setColumnWidth(1, 110)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        lay.addWidget(self.table, 1)
        for p in geo.route_points(route_id):
            self._add(p["title"], p["lat"], p["lon"])
        row = QHBoxLayout()
        row.addWidget(button(tr("pt_add"), lambda: self._add("", "", ""))); row.addWidget(button(tr("pt_del"), self._del))
        row.addWidget(button(tr("pt_up"), lambda: self._move(-1))); row.addWidget(button(tr("pt_down"), lambda: self._move(1))); row.addStretch()
        lay.addLayout(row)
        self.err = QLabel(); self.err.setObjectName("error"); self.err.setWordWrap(True); lay.addWidget(self.err)
        row = QHBoxLayout(); row.addStretch()
        row.addWidget(button(tr("cancel"), self.reject)); row.addWidget(button(tr("save"), self.save, "primary")); lay.addLayout(row)

    def _add(self, title, lat, lon):
        r = self.table.rowCount(); self.table.insertRow(r)
        for c, v in enumerate((title, lat, lon)):
            self.table.setItem(r, c, QTableWidgetItem("" if v == "" else str(v)))

    def _del(self):
        r = self.table.currentRow()
        if r >= 0:
            self.table.removeRow(r)

    def _move(self, d):
        r, n = self.table.currentRow(), self.table.rowCount()
        if r < 0 or not 0 <= r + d < n:
            return
        a = [self.table.item(r, c).text() for c in range(3)]; b = [self.table.item(r + d, c).text() for c in range(3)]
        for c in range(3):
            self.table.item(r, c).setText(b[c]); self.table.item(r + d, c).setText(a[c])
        self.table.selectRow(r + d)

    def save(self):
        pts = [{"title": self.table.item(r, 0).text(), "lat": self.table.item(r, 1).text(), "lon": self.table.item(r, 2).text()} for r in range(self.table.rowCount())]
        try:
            geo.set_route_points(self.page.ctx.user, self.route_id, pts)
            self.accept()
        except geo.GeoError as e:
            self.err.setText(tr(e.key, **e.params))
        except rbac.PermissionDenied:
            self.err.setText(tr("err_denied"))
        except Exception as e:                           
            self.err.setText(tr("err_db", e=e))


def _points_button(page):
    def run():
        r = _row(page)
        if r and RoutePointsDialog(page, r["id"], r["name"]).exec():
            page.ctx.toast(tr("route_points"), "", "ok")
    b = button(tr("route_points") + "…", run)
    b.refresh_state = lambda: b.setEnabled(_row(page) is not None)
    b.setEnabled(False)
    return b


def booking_dialog(ctx, parent):
    ent = ENTITIES["booking"]
    names = ["tour_id", "people_count"] + (["tourist_id"] if ctx.role != "tourist" else [])

    def submit(d):
        return states.create_booking(ctx.user, int(d["tour_id"]), int(d["people_count"]), int(d["tourist_id"]) if d.get("tourist_id") else None)
    lookups = None
    if ctx.role == "guide":                                          # гид бронирует только свои действующие туры
        import dbconnect as db
        rows = db.query("SELECT t.id, t.name FROM tour t JOIN guide g ON g.id=t.guide_id WHERE g.user_id=%s AND t.deleted_at IS NULL "
                        "AND t.is_published=1 AND t.status IN ('Новый','В работе') ORDER BY t.start_date", (ctx.user["id"],))
        tour = [(r["id"], r["name"]) for r in rows]
        ts = db.query("SELECT DISTINCT ts.id, CONCAT(u.last_name,' ',u.first_name) AS label FROM booking b JOIN tour t ON t.id=b.tour_id "
                      "JOIN guide g ON g.id=t.guide_id JOIN tourist ts ON ts.id=b.tourist_id JOIN app_user u ON u.id=ts.user_id "
                      "WHERE g.user_id=%s AND b.deleted_at IS NULL ORDER BY label", (ctx.user["id"],))
        lookups = {"tour_id": tour, "tourist_id": [(r["id"], r["label"]) for r in ts]}
    dlg = EntityDialog(ent, submit, None, parent, fields=[ent.f(n) for n in names], lookups=lookups, title=tr("new_booking"))
    ok = dlg.exec()
    if ok:
        ctx.toast(tr("nav_booking"), f"#{dlg.result_id}", "ok")
    return ok


def buttons(page):
    k, can = page.key, page.can
    out = []
    if k == "tour":
        if can("state"):
            out.append(StateButton(page, "tour", states.change_tour))
        if can("publish"):
            out.append(PublishButton(page))
        if can("update"):
            out.append(_equipment_button(page))
    elif k == "booking" and can("state"):
        out.append(StateButton(page, "booking", states.change_booking))
    elif k == "review" and can("moderate"):
        out += _review_buttons(page)
    elif k == "route":
        if can("publish"):
            out.append(PublishButton(page))
        if can("update"):
            out.append(_rivers_button(page)); out.append(_points_button(page))
    return out


def custom_create(page):
    user, ent = page.ctx.user, page.ent
    if page.key == "booking":
        return lambda: booking_dialog(page.ctx, page)
    if page.key == "review" and page.can("create"):
        rev = page.ent
        sql = ("SELECT b.id, CONCAT('№',b.id,' · ',tr.name) label FROM booking b JOIN tour tr ON tr.id=b.tour_id "
               "JOIN tourist ts ON ts.id=b.tourist_id WHERE b.status='Завершён' AND b.deleted_at IS NULL "
               "AND NOT EXISTS (SELECT 1 FROM review r WHERE r.booking_id=b.id)" + (" AND ts.user_id=%s" if page.role == "tourist" else ""))
        fields = [rev.f("booking_id"), rev.f("rating"), rev.f("comment")]

        def run():
            items = [(r["id"], r["label"]) for r in db.query(sql, (user["id"],) if page.role == "tourist" else ())]
            if not items:
                show_error(page, tr("err_review_not_completed"))
                return False
            dlg = EntityDialog(rev, lambda d: states.create_review(user, int(d["booking_id"]), int(d["rating"]), d["comment"]), None, page,
                               fields=fields, lookups={"booking_id": items}, title=("Новый отзыв" if i18n.language() == "ru" else "New review"))
            ok = dlg.exec()
            if ok:
                page.ctx.toast(tr("nav_review"), f"#{dlg.result_id}", "ok")
            return ok
        return run
    return None
