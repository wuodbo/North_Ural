from datetime import date, datetime
from decimal import Decimal

from PySide6.QtCore import QDate, QDateTime, Qt
from PySide6.QtGui import QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (QInputDialog, QCheckBox, QComboBox, QDateEdit, QDateTimeEdit, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                               QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit,
                               QProgressBar, QRadioButton, QStackedWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

import config
from core import i18n, importexport
from core.entities import Entity
from core.rbac import PermissionDenied
from core.repo import ConflictError, ValidationError, lookup, validate
from core.states import StateError
from gui import tasks
from gui.widgets import button, hint_label, set_error, show_error, show_info

tr = i18n.tr


def err_text(key, params=None):
    return tr(key, **{k: v for k, v in (params or {}).items() if v is not None}) if key in i18n.TEXT else key


def qdate_fmt():
    return "dd.MM.yyyy" if i18n.language() == "ru" else "MM/dd/yyyy"


# поле формы
class Field(QWidget):

    def __init__(self, f, lookup_items=None, value=None):
        super().__init__()
        self.f = f
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(1)
        k = f.kind
        if k == "textarea":
            self.w = QPlainTextEdit(); self.w.setFixedHeight(90); self.w.textChanged.connect(self._changed)
        elif k == "enum":
            self.w = QComboBox()
            for v in f.enum:
                self.w.addItem(i18n.tr_value(v), v)
            self.w.currentIndexChanged.connect(self._changed)
        elif k == "fk":
            self.w = QComboBox()
            if not f.required:
                self.w.addItem("—", None)
            for i, lb in (lookup_items if lookup_items is not None else lookup(f.fk)):
                self.w.addItem(str(lb), i)
            self.w.currentIndexChanged.connect(self._changed)
        elif k == "bool":
            self.w = QCheckBox(); self.w.stateChanged.connect(self._changed)
        elif k == "date":
            self.w = QDateEdit(QDate.currentDate()); self.w.setCalendarPopup(True); self.w.setDisplayFormat(qdate_fmt())
            self.w.dateChanged.connect(self._changed)
        elif k == "datetime":
            self.w = QDateTimeEdit(QDateTime.currentDateTime()); self.w.setCalendarPopup(True)
            self.w.setDisplayFormat(qdate_fmt() + " HH:mm"); self.w.dateTimeChanged.connect(self._changed)
        else:
            self.w = QLineEdit()
            if k == "password":
                self.w.setEchoMode(QLineEdit.EchoMode.Password)
            self.w.textChanged.connect(self._changed)
        lay.addWidget(self.w)
        self.err = QLabel(); self.err.setObjectName("error"); self.err.hide(); self.err.setWordWrap(True)
        lay.addWidget(self.err)
        self.touched = False
        self.on_change = None
        if value is not None:
            self.set_value(value)
        self.touched = False

    def _changed(self, *_):
        self.touched = True
        if self.on_change:
            self.on_change()

    def set_value(self, v):
        k, w = self.f.kind, self.w
        if v is None:
            return
        if k == "textarea":
            w.setPlainText(str(v))
        elif k in ("enum", "fk"):
            i = w.findData(v)
            if i >= 0:
                w.setCurrentIndex(i)
        elif k == "bool":
            w.setChecked(bool(v))
        elif k == "date":
            d = v if isinstance(v, date) else datetime.strptime(str(v)[:10], "%Y-%m-%d").date()
            w.setDate(QDate(d.year, d.month, d.day))
        elif k == "datetime":
            d = v if isinstance(v, datetime) else datetime.strptime(str(v)[:19], "%Y-%m-%d %H:%M:%S")
            w.setDateTime(QDateTime(d.year, d.month, d.day, d.hour, d.minute))
        else:
            w.setText(str(v) if not isinstance(v, Decimal) else str(v))

    def value(self):
        k, w = self.f.kind, self.w
        if k == "textarea":
            return w.toPlainText()
        if k in ("enum", "fk"):
            return w.currentData()
        if k == "bool":
            return 1 if w.isChecked() else 0
        if k == "date":
            return w.date().toString("yyyy-MM-dd")
        if k == "datetime":
            return w.dateTime().toString("yyyy-MM-dd HH:mm:ss")
        return w.text()

    def show_error(self, text):
        set_error(self.w, bool(text), text)
        self.err.setText(text or "")
        self.err.setVisible(bool(text))


# форма создания / редактирования
class EntityDialog(QDialog):

    def __init__(self, ent: Entity, submit, row=None, parent=None, fields=None, lookups=None, title=None):
        super().__init__(parent)
        self.ent, self.submit, self.creating = ent, submit, row is None
        self.result_id = None
        self.setWindowTitle(title or (tr("create") if self.creating else tr("edit")) + " — " + (ent.ru if i18n.language() == "ru" else ent.en))
        self.setModal(True)
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        self.fields = {}
        for f in (fields or ent.editable(self.creating)):
            fw = Field(f, (lookups or {}).get(f.name), (row or {}).get(f.name))
            fw.on_change = self.live_check
            self.fields[f.name] = fw
            form.addRow(i18n.label(f) + (" *" if f.required else ""), fw)
        lay.addLayout(form)
        self.general = QLabel(); self.general.setObjectName("error"); self.general.setWordWrap(True); self.general.hide()
        lay.addWidget(self.general)
        row_btn = QHBoxLayout(); row_btn.addStretch()
        self.save_btn = button(tr("save") + "  (Ctrl+S)", self.save, "primary")
        row_btn.addWidget(self.save_btn); row_btn.addWidget(button(tr("cancel"), self.reject))
        lay.addLayout(row_btn)
        QShortcut(QKeySequence("Ctrl+S"), self, activated=self.save)

    def data(self):
        return {n: fw.value() for n, fw in self.fields.items()}

    def live_check(self, show_all=False):
        errs = validate(self.ent, self.data(), self.creating)
        for n, fw in self.fields.items():
            if n in errs and (fw.touched or show_all):
                fw.show_error(err_text(*errs[n]))
            else:
                fw.show_error("")
        return errs

    def save(self):
        errs = self.live_check(show_all=True)            # повторная проверка перед сохранением
        if errs:
            next(iter(self.fields[n] for n in self.fields if n in errs)).w.setFocus()
            return
        try:
            self.result_id = self.submit(self.data())
            self.accept()
        except ValidationError as e:
            for n, (k, p) in e.errors.items():
                if n in self.fields:
                    self.fields[n].show_error(err_text(k, p))
        except ConflictError as e:
            self._general(err_text(e.key))
        except StateError as e:
            self._general(err_text(e.key, e.params))
        except PermissionDenied:
            self._general(tr("err_denied"))
        except Exception as e:                           
            self._general(tr("err_db", e=e))

    def _general(self, text):
        self.general.setText(text)
        self.general.show()


# фильтры (≥ 3 критериев)
class FilterDialog(QDialog):
    def __init__(self, ent: Entity, current=None, parent=None):
        super().__init__(parent)
        self.ent = ent
        self.setWindowTitle(tr("filters"))
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        grid = QGridLayout()
        self.ctrl = {}
        cur = {f["field"]: f for f in (current or [])}
        r = 0
        for f in ent.fields:
            if f.name in ("id",) or (not f.listed and f.kind != "fk"):
                continue
            grid.addWidget(QLabel(i18n.label(f)), r, 0)
            c = cur.get(f.name)
            if f.kind in ("text", "email", "phone", "textarea"):
                w = QLineEdit(); w.setPlaceholderText(tr("find")); w.setText(str(c["value"]) if c else "")
                self.ctrl[f.name] = ("like", w)
            elif f.kind in ("enum", "fk", "bool"):
                w = QComboBox(); w.addItem("—", None)
                if f.kind == "enum":
                    for v in f.enum:
                        w.addItem(i18n.tr_value(v), v)
                elif f.kind == "fk":
                    for i, lb in lookup(f.fk):
                        w.addItem(str(lb), i)
                else:
                    w.addItem(tr("yes"), 1); w.addItem(tr("no"), 0)
                if c:
                    w.setCurrentIndex(max(w.findData(c["value"]), 0))
                self.ctrl[f.name] = ("=", w)
            elif f.kind in ("int", "dec", "date", "datetime"):
                box = QHBoxLayout(); a, b = QLineEdit(), QLineEdit()
                ph = {"date": qdate_fmt().replace("dd", "дд").replace("MM", "мм").replace("yyyy", "гггг") if i18n.language() == "ru" else qdate_fmt()}
                for e_, t_ in ((a, "от" if i18n.language() == "ru" else "from"), (b, "до" if i18n.language() == "ru" else "to")):
                    e_.setPlaceholderText(t_ + (" (ГГГГ-ММ-ДД)" if f.kind in ("date", "datetime") and i18n.language() == "ru" else " (YYYY-MM-DD)" if f.kind in ("date", "datetime") else ""))
                if c and c["op"] == "between":
                    a.setText(str(c["value"][0] or "")); b.setText(str(c["value"][1] or ""))
                box.addWidget(a); box.addWidget(b)
                holder = QWidget(); holder.setLayout(box); box.setContentsMargins(0, 0, 0, 0)
                w = holder
                self.ctrl[f.name] = ("between", (a, b))
            else:
                continue
            grid.addWidget(w, r, 1)
            r += 1
        lay.addLayout(grid)
        row = QHBoxLayout(); row.addStretch()
        row.addWidget(button(tr("reset"), self.clear)); row.addWidget(button(tr("apply"), self.accept, "primary"))
        lay.addLayout(row)

    def clear(self):
        for op, w in self.ctrl.values():
            if op == "like":
                w.clear()
            elif op == "=":
                w.setCurrentIndex(0)
            else:
                w[0].clear(); w[1].clear()

    def filters(self):
        out = []
        for name, (op, w) in self.ctrl.items():
            if op == "like" and w.text().strip():
                out.append({"field": name, "op": "like", "value": w.text().strip()})
            elif op == "=" and w.currentData() is not None:
                out.append({"field": name, "op": "=", "value": w.currentData()})
            elif op == "between" and (w[0].text().strip() or w[1].text().strip()):
                out.append({"field": name, "op": "between", "value": [w[0].text().strip() or None, w[1].text().strip() or None]})
        return out


# экспорт
class ExportDialog(QDialog):
    def __init__(self, ent: Entity, has_selection: int, parent=None):
        super().__init__(parent)
        self.ent = ent
        self.setWindowTitle(tr("export"))
        self.setMinimumWidth(420)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(tr("format")))
        fr = QHBoxLayout()
        self.fmt = {}
        for key, name in (("csv", "CSV"), ("xlsx", "Excel"), ("json", "JSON"), ("pdf", "PDF")):
            rb = QRadioButton(name); self.fmt[key] = rb; fr.addWidget(rb)
        self.fmt["xlsx"].setChecked(True)
        lay.addLayout(fr)
        lay.addWidget(QLabel(tr("columns")))
        self.cols = QListWidget(); self.cols.setMaximumHeight(170)
        for f in ent.listed():
            it = QListWidgetItem(i18n.label(f)); it.setData(Qt.ItemDataRole.UserRole, f.name)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable); it.setCheckState(Qt.CheckState.Checked)
            self.cols.addItem(it)
        lay.addWidget(self.cols)
        opt = QHBoxLayout()
        opt.addWidget(QLabel(tr("encoding") + " (CSV):"))
        self.enc = QComboBox()
        for lbl, val in (("UTF-8 (Excel)", "utf-8-sig"), ("Windows-1251", "cp1251")):
            self.enc.addItem(lbl, val)
        opt.addWidget(self.enc); opt.addWidget(QLabel(tr("delimiter") + ":"))
        self.delim = QComboBox()
        for lbl, val in ((tr("auto"), None), (";", ";"), (",", ","), ("Tab", "tab")):
            self.delim.addItem(lbl, val)
        opt.addWidget(self.delim); opt.addStretch()
        lay.addLayout(opt)
        n_sel = int(has_selection)                       # число выбранных строк (0 — выбора нет)
        self.sel = QCheckBox(tr("selected_only") + (f" ({n_sel})" if n_sel else "")); self.sel.setEnabled(n_sel > 0); self.sel.setChecked(n_sel > 0)
        lay.addWidget(self.sel)
        if not n_sel:                                    # подсказка, почему флажок недоступен
            lay.addWidget(hint_label("Чтобы экспортировать часть строк, закройте окно и выделите их в таблице (Shift/Cmd+клик на Mac, Shift/Ctrl+клик на Windows)." if i18n.language() == "ru"
                                     else "To export only some rows, close this window and select them in the table (Shift/Cmd+click on Mac, Shift/Ctrl+click on Windows)."))
        self.rel = QCheckBox(tr("with_related")); self.rel.setEnabled(bool(ent.related_sql))
        lay.addWidget(self.rel)
        if ent.related_sql:
            lay.addWidget(hint_label(", ".join(ent.related_sql)))
        row = QHBoxLayout(); row.addStretch()
        row.addWidget(button(tr("cancel"), self.reject)); row.addWidget(button(tr("export"), self.accept, "primary"))
        lay.addLayout(row)

    def result_values(self):
        fmt = next(k for k, rb in self.fmt.items() if rb.isChecked())
        cols = [self.cols.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.cols.count())
                if self.cols.item(i).checkState() == Qt.CheckState.Checked]
        return fmt, cols, self.sel.isChecked(), self.rel.isChecked(), self.delim.currentData(), self.enc.currentData()


# мастер импорта
class ImportDialog(QDialog):

    def __init__(self, ent: Entity, user, parent=None):
        super().__init__(parent)
        self.ent, self.user, self.path = ent, user, None
        self.mapping, self.rows_total, self.imported, self.result = {}, 0, False, None
        self.setWindowTitle(tr("import") + " — " + (ent.ru if i18n.language() == "ru" else ent.en))
        self.setMinimumSize(760, 560)
        lay = QVBoxLayout(self)
        self.steps_lbl = QLabel(); lay.addWidget(self.steps_lbl)
        self.stack = QStackedWidget(); lay.addWidget(self.stack, 1)
        self.stack.addWidget(self._page_file()); self.stack.addWidget(self._page_map())
        self.stack.addWidget(self._page_preview()); self.stack.addWidget(self._page_result())
        nav = QHBoxLayout()
        self.back_btn = button(tr("back"), lambda: self.go(self.step - 1))
        self.next_btn = button(tr("next"), lambda: self.go(self.step + 1), "primary")
        self.run_btn = button(tr("import") + "  (Ctrl+Enter)", self.run, "primary")
        nav.addStretch(); nav.addWidget(self.back_btn); nav.addWidget(self.next_btn); nav.addWidget(self.run_btn)
        nav.addWidget(button(tr("close"), self.accept))
        lay.addLayout(nav)
        QShortcut(QKeySequence("Ctrl+Return"), self, activated=self.run)
        self.go(0)

    # шаг 1: файл
    def _page_file(self):
        w = QWidget(); v = QVBoxLayout(w)
        row = QHBoxLayout()
        self.file_lbl = QLabel("—"); self.file_lbl.setWordWrap(True); row.addWidget(self.file_lbl, 1)
        row.addWidget(button("CSV / Excel / JSON…", self.choose, "primary"))
        row.addWidget(button(tr("download_template"), self.template))
        v.addLayout(row)
        opt = QHBoxLayout()
        opt.addWidget(QLabel(tr("encoding") + " (CSV):"))
        self.enc = QComboBox()
        for lbl, val in ((tr("auto"), None), ("UTF-8", "utf-8-sig"), ("Windows-1251", "cp1251")):
            self.enc.addItem(lbl, val)
        opt.addWidget(self.enc)
        opt.addWidget(QLabel(tr("delimiter") + ":"))
        self.delim = QComboBox()
        for lbl, val in ((tr("auto"), None), (";", ";"), (",", ","), ("Tab", "tab")):
            self.delim.addItem(lbl, val)
        opt.addWidget(self.delim); opt.addStretch()
        v.addLayout(opt)
        self.enc.currentIndexChanged.connect(self.reread); self.delim.currentIndexChanged.connect(self.reread)
        v.addWidget(hint_label(("Колонки программы: " if i18n.language() == "ru" else "Program fields: ")
                               + ", ".join(i18n.label(f) for f in self.ent.fields if f.edit and f.importable)))
        self.raw_preview = QTableWidget(); self.raw_preview.setMaximumHeight(170); v.addWidget(self.raw_preview)
        self.file_info = QLabel(""); v.addWidget(self.file_info)
        v.addStretch()
        return w

    def template(self):
        p, _ = QFileDialog.getSaveFileName(self, tr("download_template"), str(config.EXPORT_DIR / f"{self.ent.key}_template.csv"), "CSV (*.csv);;Excel (*.xlsx)")
        if p:
            importexport.make_template(self.ent.key, p, "xlsx" if p.lower().endswith("xlsx") else "csv")
            show_info(self, tr("exported", path=p))

    def choose(self):
        p, _ = QFileDialog.getOpenFileName(self, tr("import"), "", "Data (*.csv *.xlsx *.json)")
        if p:
            self.load_file(p)

    def load_file(self, path):
        self.path = path
        self.reread()

    def reread(self):
        if not self.path:
            return
        try:
            self.raw = importexport.read_file(self.path, self.enc.currentData(), self.delim.currentData())
        except Exception as e:                        
            self.raw = []
            self.file_info.setText(str(e)); return
        self.file_lbl.setText(self.path)
        self.heads = list(self.raw[0]) if self.raw else []
        self.rows_total = len(self.raw)
        self.raw_preview.setColumnCount(len(self.heads)); self.raw_preview.setHorizontalHeaderLabels(self.heads)
        self.raw_preview.setRowCount(min(5, len(self.raw)))
        for r, row in enumerate(self.raw[:5]):
            for c, h in enumerate(self.heads):
                self.raw_preview.setItem(r, c, QTableWidgetItem(str(row.get(h, ""))))
        self.file_info.setText(f"{self.rows_total} " + ("строк в файле" if i18n.language() == "ru" else "rows in file"))
        self.mapping = importexport.suggest_mapping(self.ent, self.heads)
        self._fill_map()
        self._update_nav()

    # шаг 2: сопоставление
    def _page_map(self):
        w = QWidget(); v = QVBoxLayout(w)
        top = QHBoxLayout()
        top.addWidget(QLabel(tr("saved_mappings") + ":"))
        self.saved = QComboBox(); self.saved.setMinimumWidth(180); self.saved.activated.connect(self.apply_saved)
        top.addWidget(self.saved); top.addWidget(button(tr("save_mapping"), self.save_map)); top.addStretch()
        v.addLayout(top)
        self.map_table = QTableWidget(0, 3)
        self.map_table.setHorizontalHeaderLabels([tr("file_column"), tr("example"), tr("target_field")])
        self.map_table.horizontalHeader().setStretchLastSection(True); self.map_table.verticalHeader().hide()
        self.map_table.setColumnWidth(0, 220); self.map_table.setColumnWidth(1, 220)
        v.addWidget(self.map_table, 1)
        self.map_warn = QLabel(); self.map_warn.setObjectName("error"); self.map_warn.setWordWrap(True); v.addWidget(self.map_warn)
        self.combos = {}
        return w

    def _fill_map(self):
        self.map_table.setRowCount(len(self.heads)); self.combos = {}
        opts = [f for f in self.ent.fields if f.edit and f.importable]
        for r, h in enumerate(self.heads):
            self.map_table.setItem(r, 0, QTableWidgetItem(h))
            self.map_table.setItem(r, 1, QTableWidgetItem(str(self.raw[0].get(h, "")) if self.raw else ""))
            cb = QComboBox(); cb.addItem(tr("skip_col"), None)
            for f in opts:
                cb.addItem(i18n.label(f) + (" *" if f.required else ""), f.name)
            i = cb.findData(self.mapping.get(h))
            cb.setCurrentIndex(max(i, 0))
            cb.currentIndexChanged.connect(self._map_changed)
            self.map_table.setCellWidget(r, 2, cb); self.combos[h] = cb
        self._refresh_saved(); self._map_changed()

    def _map_changed(self):
        self.mapping = {h: cb.currentData() for h, cb in self.combos.items()}
        miss = importexport.missing_required(self.ent, self.mapping)
        self.map_warn.setText(tr("missing_required", fields=", ".join(i18n.label(f) for f in miss)) if miss else "")
        self.missing = bool(miss)
        self._update_nav()

    def _refresh_saved(self):
        self.saved.clear(); self.saved.addItem("—", None)
        for mid, name, mp in importexport.load_mappings(self.user["id"], self.ent.key):
            self.saved.addItem(name, mp)

    def apply_saved(self):
        mp = self.saved.currentData()
        if not mp:
            return
        for h, cb in self.combos.items():
            if h in mp:
                cb.setCurrentIndex(max(cb.findData(mp[h]), 0))

    def save_map(self):
        name, ok = QInputDialog.getText(self, tr("save_mapping"), tr("filter_name"))
        if ok and name.strip():
            importexport.save_mapping(self.user["id"], self.ent.key, name, self.mapping); self._refresh_saved()

    # шаг 3: предпросмотр
    def _page_preview(self):
        w = QWidget(); v = QVBoxLayout(w)
        self.prev_info = QLabel(); v.addWidget(self.prev_info)
        self.prev_table = QTableWidget(); v.addWidget(self.prev_table, 1)
        self.m_all = QRadioButton(tr("mode_all")); self.m_skip = QRadioButton(tr("mode_skip")); self.m_all.setChecked(True)
        v.addWidget(self.m_all); v.addWidget(self.m_skip)
        return w

    def _fill_preview(self):
        heads, rows, total, bad = importexport.preview(self.ent.key, self.path, self.mapping, self.enc.currentData(), self.delim.currentData(), 10)
        fields = [f for f in self.ent.fields if f.name in {v for v in self.mapping.values() if v}]
        self.prev_table.setColumnCount(len(fields) + 1)
        self.prev_table.setHorizontalHeaderLabels(["#"] + [i18n.label(f) for f in fields])
        self.prev_table.setRowCount(len(rows))
        for r, (n, data, errs) in enumerate(rows):
            self.prev_table.setItem(r, 0, QTableWidgetItem(str(n)))
            for c, f in enumerate(fields, 1):
                it = QTableWidgetItem("" if f.name not in data else ("•••" if f.kind == "password" else str(data[f.name])))
                if f.name in errs:
                    it.setBackground(QColor(240, 110, 90, 140)); it.setToolTip(err_text(*errs[f.name]))
                self.prev_table.setItem(r, c, it)
        self.prev_info.setText(tr("rows_with_errors", total=total, bad=bad))

    # шаг 4: результат
    def _page_result(self):
        w = QWidget(); v = QVBoxLayout(w)
        self.bar = QProgressBar(); self.bar.setRange(0, 100); v.addWidget(self.bar)
        self.summary = QLabel(""); self.summary.setWordWrap(True); v.addWidget(self.summary)
        self.result_table = QTableWidget(0, 2)
        self.result_table.setHorizontalHeaderLabels(["#", "Error" if i18n.language() == "en" else "Ошибка"])
        self.result_table.horizontalHeader().setStretchLastSection(True)
        v.addWidget(self.result_table, 1)
        self.report_btn = button(tr("save_error_report"), self.save_report); v.addWidget(self.report_btn)
        return w

    # навигация
    def go(self, step):
        step = max(0, min(3, step))
        if step == 2:
            self._fill_preview()
        self.step = step
        self.stack.setCurrentIndex(step)
        names = [tr("step_file"), tr("step_map"), tr("step_preview"), tr("step_result")]
        self.steps_lbl.setText("   ›   ".join(f"<b>{i + 1}. {n}</b>" if i == step else f"{i + 1}. {n}" for i, n in enumerate(names)))
        self.steps_lbl.setTextFormat(Qt.TextFormat.RichText)
        self._update_nav()

    def _update_nav(self):
        if not hasattr(self, "run_btn"):
            return
        has = bool(self.path and getattr(self, "raw", None))
        self.back_btn.setEnabled(self.step in (1, 2))
        self.back_btn.setVisible(self.step < 3)
        self.next_btn.setVisible(self.step < 2)
        self.next_btn.setEnabled(has and (self.step == 0 or not getattr(self, "missing", False)))
        self.run_btn.setVisible(self.step == 2)
        self.run_btn.setEnabled(has and not getattr(self, "missing", False))

    def run(self):
        if self.step != 2 or not self.run_btn.isEnabled():
            return
        self.go(3)
        self.run_btn.setEnabled(False); self.bar.setValue(0)
        mode = "all_or_nothing" if self.m_all.isChecked() else "skip_errors"
        tasks.run_async(importexport.run_import, self.user, self.ent.key, self.path, mode, mapping=self.mapping,
                        encoding=self.enc.currentData(), delimiter=self.delim.currentData(),
                        on_done=self._done, on_fail=self._fail, on_progress=self.bar.setValue)

    def _done(self, res):
        self.result = res
        self.bar.setValue(100)
        self.imported = res.ok > 0
        self.result_table.setRowCount(len(res.errors))
        for i, (n, e) in enumerate(res.errors):
            self.result_table.setItem(i, 0, QTableWidgetItem(str(n)))
            msg = "; ".join(f"{k}: {err_text(*v)}" for k, v in e.items()) if isinstance(e, dict) else str(e)
            self.result_table.setItem(i, 1, QTableWidgetItem(msg))
        self.report_btn.setVisible(bool(res.errors))
        self.summary.setText(tr("import_rolled_back", err=res.error_count) if res.rolled_back else tr("import_done", ok=res.ok, err=res.error_count))

    def _fail(self, msg):
        self.summary.setText(msg)
        show_error(self, msg)

    def save_report(self):
        p, _ = QFileDialog.getSaveFileName(self, tr("save_error_report"), str(config.EXPORT_DIR / "import_errors.csv"), "CSV (*.csv)")
        if p and self.result:
            rows = [{"n": n, "e": "; ".join(f"{k}: {err_text(*v)}" for k, v in e.items()) if isinstance(e, dict) else str(e)} for n, e in self.result.errors]
            importexport.export_file(p, "csv", [("n", "#"), ("e", "Error")], rows)
