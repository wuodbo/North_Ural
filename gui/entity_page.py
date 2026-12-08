import base64
import math
import os

import pymysql
from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSettings, Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QHeaderView,
                               QInputDialog, QLabel, QLineEdit, QMenu, QPushButton, QSpinBox, QTabBar, QTableView, QVBoxLayout, QWidget)

import config
from core import i18n, importexport, rbac
from core.repo import ConflictError, Repo, ValidationError, delete_filter, save_filter, saved_filters
from core.rbac import PermissionDenied
from gui import tasks
from gui.forms import EntityDialog, ExportDialog, FilterDialog, ImportDialog, err_text
from gui.widgets import FlowLayout, button, confirm, show_error, show_info

tr = i18n.tr
PAGE_SIZES = (10, 25, 50, 100)


class RowsModel(QAbstractTableModel):
    def __init__(self, ent):
        super().__init__()
        self.ent, self.cols, self.rows, self.marks = ent, ent.listed(), [], {}

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.cols)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        f, row = self.cols[index.column()], self.rows[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            return i18n.fmt_cell(f, row.get(f.column))
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter) if f.kind in ("int", "dec") else int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        if role == Qt.ItemDataRole.UserRole:
            return row["id"]
        if role == Qt.ItemDataRole.ToolTipRole:
            return i18n.fmt_cell(f, row.get(f.column))
        return None

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return i18n.label(self.cols[section]) + (" " + self.marks[section] if section in self.marks else "")
        return None

    def set_rows(self, rows):
        self.beginResetModel(); self.rows = rows; self.endResetModel()

    def refresh_headers(self):
        self.headerDataChanged.emit(Qt.Orientation.Horizontal, 0, len(self.cols) - 1)


class FrozenTable(QTableView):

    def __init__(self, model):
        super().__init__()
        self.setModel(model)
        self.pinned = []
        self.frozen = QTableView(self)
        self.frozen.setObjectName("frozen")
        self.frozen.setModel(model)
        self.frozen.setSelectionModel(self.selectionModel())
        self.frozen.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.frozen.verticalHeader().hide()
        self.frozen.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.frozen.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.frozen.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.frozen.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.frozen.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.frozen.setAlternatingRowColors(True)
        self.frozen.hide()
        self.viewport().stackUnder(self.frozen)
        for t in (self, self.frozen):
            t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
            t.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
            t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
            t.verticalHeader().setDefaultSectionSize(30)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setAlternatingRowColors(True)
        self.horizontalHeader().sectionResized.connect(self._section_resized)
        self.verticalHeader().sectionResized.connect(lambda i, o, n: self.frozen.setRowHeight(i, n))
        self.frozen.verticalScrollBar().valueChanged.connect(self.verticalScrollBar().setValue)
        self.verticalScrollBar().valueChanged.connect(self.frozen.verticalScrollBar().setValue)
        self.frozen.doubleClicked.connect(self.doubleClicked)

    def _section_resized(self, logical, old, new):
        if logical in self.pinned:
            self.frozen.setColumnWidth(logical, new)
            self._geometry()

    def set_pinned(self, logicals):
        self.pinned = list(logicals)
        hdr, fh = self.horizontalHeader(), self.frozen.horizontalHeader()
        for i, l in enumerate(self.pinned):                      # закреплённые — первыми
            hdr.moveSection(hdr.visualIndex(l), i)
        for c in range(self.model().columnCount()):
            self.frozen.setColumnHidden(c, c not in self.pinned)
            if c in self.pinned:
                self.frozen.setColumnWidth(c, self.columnWidth(c))
        for i, l in enumerate(self.pinned):
            fh.moveSection(fh.visualIndex(l), i)
        for r in range(self.model().rowCount()):
            self.frozen.setRowHeight(r, self.rowHeight(r))
        self._geometry()

    def _geometry(self):
        if not self.pinned:
            self.frozen.hide()
            return
        w = sum(self.frozen.columnWidth(c) for c in self.pinned)
        self.frozen.setGeometry(self.verticalHeader().width() + self.frameWidth(), self.frameWidth(), w + 2,
                                self.viewport().height() + self.horizontalHeader().height())
        self.frozen.show()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._geometry()

    def scrollTo(self, index, hint=QAbstractItemView.ScrollHint.EnsureVisible):
        if index.column() not in self.pinned:
            super().scrollTo(index, hint)

    def updateGeometries(self):
        super().updateGeometries()
        if hasattr(self, "frozen"):
            self._geometry()


class EntityPage(QWidget):
    def __init__(self, entity_key, ctx):
        super().__init__()
        self.ctx = ctx
        self.key = entity_key
        self.repo = Repo(entity_key, ctx.user)
        self.ent = self.repo.ent
        self.role = ctx.role
        self.filters, self.search, self.sort = [], "", []
        self.page, self.size, self.total, self.trash = 1, 25, 0, False
        self.extra_buttons = []
        self.crumbs = True                      # менять «хлебные крошки» главного окна (отключается внутри админ-панели)
        self.settings = QSettings("NorthUral", "SeverUral")
        self.can = lambda a: rbac.can(self.role, self.key, a)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        # верхняя панель
        top = QHBoxLayout()
        self.search_edit = QLineEdit(); self.search_edit.setPlaceholderText(tr("search") + "…  (Ctrl+F)")
        self._debounce = QTimer(self, singleShot=True, interval=300)
        self._debounce.timeout.connect(self._apply_search)
        self.search_edit.textChanged.connect(lambda _: self._debounce.start())
        top.addWidget(self.search_edit, 1)
        self.filter_btn = QPushButton(tr("filters") + " ▾"); self.filter_btn.clicked.connect(self._filter_menu)
        top.addWidget(self.filter_btn)
        top.addWidget(button(tr("refresh"), self.reload, tip="F5"))
        root.addLayout(top)
        # вкладки «Список / Корзина»
        self.tabs = QTabBar()
        self.tabs.addTab(tr("list"))
        if self.can("restore") and self.ent.soft:
            self.tabs.addTab(tr("trash"))
        self.tabs.currentChanged.connect(self._tab)
        root.addWidget(self.tabs)
        # кнопки действий
        self.actions = FlowLayout()
        self.btn_create = button(tr("create"), self.create, "primary"); self.btn_edit = button(tr("edit"), self.edit)
        self.btn_delete = button(tr("delete"), self.delete, "danger"); self.btn_restore = button(tr("restore"), self.restore)
        self.btn_purge = button(tr("purge"), self.purge, "danger")
        self.btn_import = button(tr("import"), self.do_import, tip="Ctrl+I"); self.btn_export = button(tr("export"), self.do_export, tip="Ctrl+E")
        for b, a in ((self.btn_create, "create"), (self.btn_edit, "update"), (self.btn_delete, "delete")):
            if self.can(a):
                self.actions.addWidget(b)
        self.actions.addWidget(self.btn_restore); self.actions.addWidget(self.btn_purge)
        from gui import extras
        self.custom_create = extras.custom_create(self)
        if self.custom_create and not self.btn_create.isVisible():
            pass
        for b in extras.buttons(self):
            self.actions.addWidget(b); self.extra_buttons.append(b)
        for b in (self.btn_import, self.btn_export):
            b.setProperty("compact", "true")
        if self.can("import"):
            top.insertWidget(2, self.btn_import)
        if self.can("export"):
            top.insertWidget(2, self.btn_export)
        root.addLayout(self.actions)
        # таблица
        self.model = RowsModel(self.ent)
        self.table = FrozenTable(self.model)
        self.table.horizontalHeader().setSectionsMovable(True)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.horizontalHeader().setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.horizontalHeader().customContextMenuRequested.connect(self._header_menu)
        for hdr in (self.table.horizontalHeader(), self.table.frozen.horizontalHeader()):
            hdr.setSectionsClickable(True)
            hdr.sectionClicked.connect(self._sort_click)
        self.table.doubleClicked.connect(lambda _: self.edit() if self.can("update") and not self.trash else self.details())
        self.table.selectionModel().selectionChanged.connect(lambda *_: self._enable())
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._row_menu)
        root.addWidget(self.table, 1)
        fm = self.table.fontMetrics()
        base = {"text": 170, "email": 190, "phone": 130, "textarea": 260, "date": 110, "datetime": 150, "enum": 120, "fk": 190, "bool": 110, "dec": 90, "int": 70}
        for c, f in enumerate(self.model.cols):
            w = max(base.get(f.kind, 130), fm.horizontalAdvance(i18n.label(f)) + 58)
            self.table.setColumnWidth(c, 60 if f.name == "id" else (240 if f.name == "name" else w))
        # пагинация
        pg = QHBoxLayout()
        self.total_lbl = QLabel(); pg.addWidget(self.total_lbl); pg.addStretch()
        pg.addWidget(QLabel(tr("per_page")))
        self.size_box = QComboBox(); [self.size_box.addItem(str(s), s) for s in PAGE_SIZES]; self.size_box.setCurrentIndex(1)
        self.size_box.currentIndexChanged.connect(self._size_changed); pg.addWidget(self.size_box)
        self.prev_btn = button("◀", lambda: self.goto(self.page - 1)); self.next_btn = button("▶", lambda: self.goto(self.page + 1))
        self.page_spin = QSpinBox(); self.page_spin.setMinimum(1); self.page_spin.editingFinished.connect(lambda: self.goto(self.page_spin.value()))
        self.pages_lbl = QLabel()
        pg.addWidget(self.prev_btn); pg.addWidget(QLabel(tr("page"))); pg.addWidget(self.page_spin); pg.addWidget(self.pages_lbl); pg.addWidget(self.next_btn)
        root.addLayout(pg)
        QShortcut(QKeySequence("F5"), self, activated=self.reload)
        self._restore_columns()
        self.reload()

    # данные
    def reload(self):
        try:
            rows, self.total = self.repo.list(self.filters, self.sort, self.page, self.size, self.search, self.trash)
            if not rows and self.page > 1:
                self.page = max(1, math.ceil(self.total / self.size)); return self.reload()
        except PermissionDenied:
            rows, self.total = [], 0
        except pymysql.MySQLError as e:
            self.ctx.toast(tr("err_offline"), str(e), "error"); return
        self.model.set_rows(rows)
        self.table.set_pinned(self.table.pinned)
        pages = max(1, math.ceil(self.total / self.size))
        self.page_spin.blockSignals(True); self.page_spin.setMaximum(pages); self.page_spin.setValue(self.page); self.page_spin.blockSignals(False)
        self.pages_lbl.setText(f"{tr('of')} {pages}")
        self.total_lbl.setText(f"{tr('total')}: {self.total}")
        self.prev_btn.setEnabled(self.page > 1); self.next_btn.setEnabled(self.page < pages)
        self.filter_btn.setText(tr("filters") + (f" ({len(self.filters)})" if self.filters else "") + " ▾")
        self._marks(); self._enable()
        self.actions.invalidate()

    def _marks(self):
        self.model.marks = {}
        for rank, (name, d) in enumerate(self.sort, 1):
            for c, f in enumerate(self.model.cols):
                if f.name == name or f.column == name:
                    self.model.marks[c] = ("▲" if d == "asc" else "▼") + (str(rank) if len(self.sort) > 1 else "")
        self.model.refresh_headers()

    def _apply_search(self):
        self.search = self.search_edit.text().strip(); self.page = 1; self.reload()

    def goto(self, p):
        pages = max(1, math.ceil(self.total / self.size))
        self.page = min(max(1, p), pages); self.reload()

    def _size_changed(self):
        self.size = self.size_box.currentData(); self.page = 1; self.reload()

    def _tab(self, i):
        self.trash = i == 1; self.page = 1; self.reload()
        if self.crumbs and hasattr(self.ctx, "set_crumbs"):
            self.ctx.set_crumbs([tr("trash")] if self.trash else [])

    def selected_ids(self):
        rows = {i.row() for i in self.table.selectionModel().selectedIndexes()}
        if not rows:                                     
            cur = self.table.currentIndex()
            if cur.isValid() and self.table.selectionModel().isRowSelected(cur.row(), QModelIndex()):
                rows = {cur.row()}
        return [self.model.rows[r]["id"] for r in sorted(rows) if r < len(self.model.rows)]

    def _enable(self):
        n = len(self.selected_ids())
        one = n == 1
        self.btn_edit.setEnabled(one and not self.trash); self.btn_delete.setEnabled(n > 0 and not self.trash)
        self.btn_delete.setVisible(self.can("delete") and not self.trash); self.btn_edit.setVisible(self.can("update") and not self.trash)
        self.btn_create.setVisible(self.can("create") and not self.trash)
        self.btn_restore.setVisible(self.trash); self.btn_restore.setEnabled(n > 0)
        self.btn_purge.setVisible(self.trash and self.can("purge")); self.btn_purge.setEnabled(n > 0)
        for b in self.extra_buttons:
            b.setVisible(not self.trash)
            if hasattr(b, "refresh_state"):
                b.refresh_state()
        for b in (self.btn_create, self.btn_edit, self.btn_delete, self.btn_restore, self.btn_purge, *self.extra_buttons):
            b.setProperty("compact", "true")
        self.actions.invalidate()

    # сортировка
    def _sort_click(self, logical):
        f = self.model.cols[logical]
        shift = bool(QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier)
        cur = dict(self.sort)
        d = "desc" if cur.get(f.name) == "asc" else "asc"
        if shift:                                      # Shift+клик — добавить колонку в мультисортировку
            self.sort = [(n, dd) for n, dd in self.sort if n != f.name] + [(f.name, d)] if f.name in cur else self.sort + [(f.name, "asc")]
        else:
            self.sort = [(f.name, d)]
        self.page = 1; self.reload()

    def _header_menu(self, pos):
        hdr = self.table.horizontalHeader()
        logical = hdr.logicalIndexAt(pos)
        m = QMenu(self)
        if logical >= 0:
            vis = hdr.visualIndex(logical)
            m.addAction(tr("pin") + f" → {i18n.label(self.model.cols[logical])}", lambda: self._pin(vis + 1))
        m.addAction(tr("unpin"), lambda: self._pin(0))
        m.addAction("Reset sort" if i18n.language() == "en" else "Сбросить сортировку", self._reset_sort)
        m.exec(hdr.mapToGlobal(pos))

    def _pin(self, count):
        hdr = self.table.horizontalHeader()
        self.table.set_pinned([hdr.logicalIndex(i) for i in range(count)]); self._save_columns()

    def _reset_sort(self):
        self.sort = []; self.reload()

    # фильтры
    def _filter_menu(self):
        m = QMenu(self)
        m.addAction(("Настроить критерии…" if i18n.language() == "ru" else "Configure criteria…"), self.open_filters)
        uid = (self.ctx.user or {}).get("id")
        if uid:
            m.addAction(tr("save_filter") + "…", self.save_current_filter)
            saved = saved_filters(uid, self.key)
            if saved:
                m.addSeparator()
                for fid, name, payload in saved:
                    m.addAction("★ " + name, lambda p=payload: self.apply_payload(p))
                sub = m.addMenu(("Удалить сохранённый" if i18n.language() == "ru" else "Delete saved"))
                for fid, name, _ in saved:
                    sub.addAction(name, lambda i=fid: (delete_filter(uid, i), self.ctx.toast(tr("delete"), name)))
        m.addSeparator()
        m.addAction(tr("reset"), self.reset_filters)
        m.exec(self.filter_btn.mapToGlobal(self.filter_btn.rect().bottomLeft()))

    def open_filters(self):
        d = FilterDialog(self.ent, self.filters, self)
        if d.exec():
            self.filters = d.filters(); self.page = 1; self.reload()

    def reset_filters(self):
        self.filters, self.search, self.sort, self.page = [], "", [], 1
        self.search_edit.blockSignals(True); self.search_edit.clear(); self.search_edit.blockSignals(False)
        self.reload()

    def payload(self):
        return {"filters": self.filters, "search": self.search, "sort": self.sort}

    def apply_payload(self, p):
        self.filters, self.search, self.sort = p.get("filters", []), p.get("search", ""), [tuple(x) for x in p.get("sort", [])]
        self.search_edit.blockSignals(True); self.search_edit.setText(self.search); self.search_edit.blockSignals(False)
        self.page = 1; self.reload()

    def save_current_filter(self):
        name, ok = QInputDialog.getText(self, tr("save_filter"), tr("filter_name"))
        if ok and name.strip():
            save_filter(self.ctx.user["id"], self.key, name, self.payload())
            self.ctx.toast(tr("save_filter"), name.strip(), "ok")

    # CRUD
    def _run(self, fn, ok_text=None):
        try:
            fn()
            if ok_text:
                self.ctx.toast(ok_text, "", "ok")
            self.reload(); return True
        except ConflictError as e:
            show_error(self, err_text(e.key))
        except PermissionDenied:
            show_error(self, tr("err_denied"))
        except Exception as e:                          
            from core.states import StateError
            show_error(self, err_text(e.key, e.params) if isinstance(e, StateError) else tr("err_db", e=e))
        return False

    def _lookups(self):
        if self.role == "guide" and self.key == "tour":
            from core import catalog
            gid = catalog.guide_id_of_user(self.ctx.user["id"])
            g = catalog.guide_info(gid) if gid else None
            return {"guide_id": [(gid, f"{g['last_name']} {g['first_name']}")]} if g else None
        return None

    def create(self):
        if self.custom_create:
            if self.custom_create():
                self.reload()
            return
        d = EntityDialog(self.ent, lambda data: self.repo.create(data), None, self, lookups=self._lookups())
        if d.exec():
            self.ctx.toast(tr("create"), f"#{d.result_id}", "ok"); self.reload()

    def edit(self):
        ids = self.selected_ids()
        if len(ids) != 1 or not self.can("update"):
            return
        row = self.repo.get(ids[0])
        if not row:
            return
        d = EntityDialog(self.ent, lambda data: (self.repo.update(ids[0], data), ids[0])[1], row, self, lookups=self._lookups())
        if d.exec():
            self.ctx.toast(tr("edit"), f"#{ids[0]}", "ok"); self.reload()

    def delete(self):
        ids = self.selected_ids()
        if ids and confirm(self, tr("confirm_delete")):
            self._run(lambda: [self.repo.soft_delete(i) for i in ids], tr("delete"))

    def restore(self):
        ids = self.selected_ids()
        if ids:
            self._run(lambda: [self.repo.restore(i) for i in ids], tr("restore"))

    def purge(self):
        ids = self.selected_ids()
        if ids and confirm(self, tr("confirm_purge")):
            self._run(lambda: [self.repo.purge(i) for i in ids], tr("purge"))

    def details(self):
        ids = self.selected_ids()
        if len(ids) != 1:
            return
        r = next((x for x in self.model.rows if x["id"] == ids[0]), None)
        d = QDialog(self); d.setWindowTitle(self.ent.ru if i18n.language() == "ru" else self.ent.en); d.setMinimumWidth(420)
        form = QFormLayout(d)
        for f in self.model.cols:
            lb = QLabel(i18n.fmt_cell(f, r.get(f.column))); lb.setWordWrap(True); lb.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            form.addRow(i18n.label(f), lb)
        form.addRow(button(tr("close"), d.accept))
        d.exec()

    def _row_menu(self, pos):
        if not self.selected_ids():
            return
        m = QMenu(self)
        m.addAction(tr("details"), self.details)
        if not self.trash and self.can("update"):
            m.addAction(tr("edit"), self.edit)
        if not self.trash and self.can("delete"):
            m.addAction(tr("delete"), self.delete)
        if self.trash:
            m.addAction(tr("restore"), self.restore)
        if self.can("export"):
            m.addAction(tr("export") + " (" + tr("selected_only").lower() + ")", self.do_export)
        m.exec(self.table.viewport().mapToGlobal(pos))

    # импорт / экспорт
    def do_import(self):
        if not self.can("import"):
            return
        d = ImportDialog(self.ent, self.ctx.user, self)
        d.exec()
        if d.imported:
            self.reload()

    def do_export(self):
        if not self.can("export"):
            return
        picked = self.selected_ids()                    
        d = ExportDialog(self.ent, len(picked), self)
        if not d.exec():
            return
        fmt, cols, selected, related, delim, enc = d.result_values()
        if not cols:
            return
        ext = {"xlsx": "xlsx", "csv": "csv", "json": "json", "pdf": "pdf"}[fmt]
        default = str(config.EXPORT_DIR / f"{self.key}.{ext}")
        path, _ = QFileDialog.getSaveFileName(self, tr("export"), default, f"*.{ext}")
        if not path:
            return
        ids = picked if (selected and picked) else None
        from PySide6.QtWidgets import QProgressDialog
        dlg = QProgressDialog(tr("export") + "…", None, 0, 100, self)
        dlg.setWindowTitle(tr("export")); dlg.setWindowModality(Qt.WindowModality.WindowModal); dlg.setMinimumDuration(0); dlg.setAutoClose(False); dlg.setValue(0)

        def done(r):
            dlg.close()
            self.ctx.toast(tr("export"), tr("exported", path=os.path.basename(r[0])) + (f" — {r[1]} " + ("строк" if i18n.language() == "ru" else "rows")), "ok")

        def fail(m):
            dlg.close(); show_error(self, m)
        tasks.run_async(importexport.export_entity, self.ctx.user, self.key, fmt, path, cols, self.filters, self.sort, self.search, ids, related,
                        delim, enc, on_done=done, on_fail=fail, on_progress=dlg.setValue)

    def focus_search(self):
        self.search_edit.setFocus(); self.search_edit.selectAll()

    # состояние колонок
    def _skey(self):
        return f"cols/{(self.ctx.user or {}).get('id', 0)}/{self.key}"

    def _save_columns(self):
        st = bytes(self.table.horizontalHeader().saveState())
        self.settings.setValue(self._skey(), base64.b64encode(st).decode())
        self.settings.setValue(self._skey() + "/pin", len(self.table.pinned))

    def _restore_columns(self):
        v = self.settings.value(self._skey())
        if v:
            try:
                self.table.horizontalHeader().restoreState(base64.b64decode(v))
            except Exception:                          
                pass
        n = int(self.settings.value(self._skey() + "/pin", 0) or 0)
        if n:
            hdr = self.table.horizontalHeader()
            self.table.set_pinned([hdr.logicalIndex(i) for i in range(n)])

    def closeEvent(self, e):
        self._save_columns(); super().closeEvent(e)

    def save_state(self):
        self._save_columns()
