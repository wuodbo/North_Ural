import html
import time

from PySide6.QtCore import QPoint, QPointF, QRectF, QTimer, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

import config
from core import geo, i18n, media, rbac
from gui import tasks
from gui.widgets import button, hint_label, show_error

tr = i18n.tr
_CACHE = {}                    
_TTL = 60
_PALETTE = [(46, 125, 80), (52, 112, 140), (130, 95, 60), (100, 80, 140), (150, 90, 70), (60, 110, 110)]


# фото
def photo_pixmap(kind, owner_id):
    key, now = (kind, owner_id), time.monotonic()
    hit = _CACHE.get(key)
    if hit and now - hit[0] < _TTL:
        return hit[1]
    pm = None
    try:
        got = media.get(kind, owner_id)
        if got:
            pm = QPixmap()
            if not pm.loadFromData(got[0]):
                pm = None
    except Exception:                           
        pm = None
    _CACHE[key] = (now, pm)
    return pm


def invalidate(kind, owner_id):
    _CACHE.pop((kind, owner_id), None)


def _initials(name):
    return "".join(p[0] for p in str(name).split()[:2]).upper()


def _placeholder(p, kind, oid, name, w, h):
    c = QColor(*_PALETTE[(oid or 0) % len(_PALETTE)])
    g = QLinearGradient(0, 0, w, h)
    g.setColorAt(0, c.lighter(125)); g.setColorAt(1, c.darker(135))
    p.fillRect(0, 0, w, h, QBrush(g))
    if kind == "guide":
        f = QFont(p.font()); f.setPixelSize(max(10, int(h * 0.38))); f.setBold(True); p.setFont(f)
        p.setPen(QColor(255, 255, 255, 235))
        p.drawText(QRectF(0, 0, w, h), int(Qt.AlignmentFlag.AlignCenter), _initials(name) or "?")
    else:                                                # горы и солнце
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 70)); p.drawEllipse(QPointF(w * 0.78, h * 0.28), h * 0.10, h * 0.10)
        p.setBrush(QColor(255, 255, 255, 60)); p.drawPolygon(QPolygonF([QPointF(0, h), QPointF(w * 0.32, h * 0.38), QPointF(w * 0.62, h)]))
        p.setBrush(QColor(255, 255, 255, 95)); p.drawPolygon(QPolygonF([QPointF(w * 0.35, h), QPointF(w * 0.68, h * 0.5), QPointF(w, h)]))


def render_photo(kind, owner_id, name, w, h, radius=8):
    pm = QPixmap(w, h)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    clip = QPainterPath(); clip.addRoundedRect(QRectF(0, 0, w, h), radius, radius); p.setClipPath(clip)
    src = photo_pixmap(kind, owner_id)
    if src:
        sc = src.scaled(w, h, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
        p.drawPixmap((w - sc.width()) // 2, (h - sc.height()) // 2, sc)
    else:
        _placeholder(p, kind, owner_id, name, w, h)
    p.end()
    return pm


class PhotoLabel(QLabel):

    def __init__(self, kind, owner_id, name, w, h, radius=8):
        super().__init__()
        self.kind, self.owner_id, self.name_, self.w_, self.h_, self.radius = kind, owner_id, name, w, h, radius
        self.setFixedSize(w, h)
        self.refresh()

    def refresh(self):
        self.setPixmap(render_photo(self.kind, self.owner_id, self.name_, self.w_, self.h_, self.radius))


def pick_and_save(parent, ctx, kind, owner_id):
    path, _ = QFileDialog.getOpenFileName(parent, tr("photo_pick"), "", "Images (*.jpg *.jpeg *.png *.webp *.bmp *.gif)")
    if not path:
        return False
    try:
        with open(path, "rb") as fh:
            raw = fh.read(config.PHOTO_MAX_INPUT_MB * 1024 * 1024 + 1)
        media.set_photo(ctx.user, kind, owner_id, raw)
    except media.MediaError as e:
        show_error(parent, tr(e.key, **e.params)); return False
    except rbac.PermissionDenied:
        show_error(parent, tr("err_denied")); return False
    except Exception as e:           
        show_error(parent, tr("err_db", e=e)); return False
    invalidate(kind, owner_id)
    ctx.toast(tr("photo_btn"), tr("photo_saved"), "ok")
    return True


def remove(parent, ctx, kind, owner_id):
    try:
        media.remove_photo(ctx.user, kind, owner_id)
    except Exception as e:                       
        show_error(parent, tr("err_db", e=e)); return False
    invalidate(kind, owner_id)
    ctx.toast(tr("photo_btn"), tr("photo_removed"), "ok")
    return True


class PhotoControls(QWidget):

    def __init__(self, ctx, kind, owner_id, photo_label=None, on_change=None):
        super().__init__()
        row = QHBoxLayout(self); row.setContentsMargins(0, 0, 0, 0)
        self.ctx, self.kind, self.owner_id, self.label, self.on_change = ctx, kind, owner_id, photo_label, on_change
        try:
            self.allowed = media.can_edit(ctx.user, kind, owner_id)
        except Exception:                         
            self.allowed = False
        if self.allowed:
            row.addWidget(button(tr("photo_upload"), lambda: self._do(True)))
            row.addWidget(button(tr("photo_remove"), lambda: self._do(False)))
        row.addStretch()
        self.setVisible(self.allowed)

    def _do(self, upload):
        ok = pick_and_save(self, self.ctx, self.kind, self.owner_id) if upload else remove(self, self.ctx, self.kind, self.owner_id)
        if ok:
            if self.label is not None:
                self.label.refresh()
            if self.on_change:
                self.on_change()


# карта
def _png(raw):
    pm = QPixmap()
    return pm if pm.loadFromData(raw) else None


class MapView(QWidget):

    expand_requested = Signal()

    def __init__(self, w=600, h=260, flexible=False, fluid=False):
        super().__init__()
        self.flexible, self._route_id = flexible, None
        if flexible or fluid:
            self._resize_timer = QTimer(self, singleShot=True, interval=300, timeout=lambda: self.load(self._route_id))
        if flexible:
            self.setMinimumSize(w, h); self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        elif fluid:
            self.setMinimumWidth(w); self.setFixedHeight(h); self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.setFixedSize(w, h); self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._plan, self._tiles, self._token = None, {}, 0
        self._pts, self._view = [], None                  # точки (lat, lon) и текущий вид (z, cx, cy) для интерактивной карты
        self._off, self._press = QPoint(0, 0), None
        self._msg = tr("map_loading")
        if flexible:
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            self._zoom_timer = QTimer(self, singleShot=True, interval=180, timeout=self._refresh)

    def mouseDoubleClickEvent(self, e):
        if not self.flexible:
            self.expand_requested.emit()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if hasattr(self, "_resize_timer") and self._route_id is not None:
            self._resize_timer.start()                   # не перекачиваем плитки на каждый пиксель

    def load(self, route_id):
        self._route_id = route_id
        try:
            pts = geo.route_points(route_id)
        except Exception as e:                        
            self._msg = tr("map_err", e=e); self.update(); return
        if not pts:
            self._plan, self._msg = None, tr("map_no_points"); self.update(); return
        self.setToolTip("\n".join(f"{i}. {p['title'] or '—'}" for i, p in enumerate(pts, 1)))
        self._pts = [(p["lat"], p["lon"]) for p in pts]
        plan = geo.map_plan(self._pts, self.width(), self.height())
        self._view, self._off = (plan["z"], plan["cx"], plan["cy"]), QPoint(0, 0)
        self._fetch(plan)

    def _fetch(self, plan):
        self._plan = plan
        self._tiles, self._msg = {}, tr("map_loading")
        self._token += 1
        tok = self._token
        tasks.run_async(geo.fetch_tiles, plan, on_done=lambda r: self._done(tok, r), on_fail=lambda m: self._fail(tok, m))
        self.update()

    def _refresh(self):
        z, cx, cy = self._view
        self._fetch(geo.view_plan(self._pts, z, cx, cy, self.width(), self.height()))

    # управление (только в развёрнутой карте): колесо — масштаб, перетаскивание — перемещение
    def zoom_by(self, dz, anchor=None):
        if not self.flexible or not self._view:
            return
        z, cx, cy = self._view
        nz = max(geo.MIN_ZOOM, min(geo.MAX_VIEW_ZOOM, z + dz))
        if nz == z:
            return
        a = anchor or QPoint(self.width() // 2, self.height() // 2)           # приближаем к точке под курсором
        k = 2 ** (nz - z)
        wx, wy = cx - self.width() / 2 + a.x(), cy - self.height() / 2 + a.y()
        self._view = (nz, wx * k - (a.x() - self.width() / 2), wy * k - (a.y() - self.height() / 2))
        z, cx, cy = self._view
        self._plan = geo.view_plan(self._pts, z, cx, cy, self.width(), self.height())
        self._tiles, self._off = {}, QPoint(0, 0)                              # линия и точки сразу на новом месте, плитки — через миг
        self.update()
        self._zoom_timer.start()

    def wheelEvent(self, e):
        if self.flexible:
            self.zoom_by(1 if e.angleDelta().y() > 0 else -1, e.position().toPoint())

    def mousePressEvent(self, e):
        if self.flexible and e.button() == Qt.MouseButton.LeftButton:
            self._press = e.position().toPoint(); self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        if self.flexible and self._press is not None:
            self._off = e.position().toPoint() - self._press; self.update()

    def mouseReleaseEvent(self, e):
        if self.flexible and self._press is not None:
            self._press = None; self.setCursor(Qt.CursorShape.OpenHandCursor)
            if (self._off.x() or self._off.y()) and self._view:
                z, cx, cy = self._view
                self._view, self._off = (z, cx - self._off.x(), cy - self._off.y()), QPoint(0, 0)
                self._refresh()

    def _done(self, tok, res):
        try:
            if tok != self._token:
                return
            self._tiles = {k: pm for k, raw in res["tiles"].items() if (pm := _png(raw))}
            self._msg = tr("map_err", e=res["error"]) if (res["error"] and not self._tiles) else ""
            self.update()
        except RuntimeError:                             # окно уже закрыто
            pass

    def _fail(self, tok, msg):
        try:
            if tok == self._token:
                self._msg = tr("map_err", e=msg); self.update()
        except RuntimeError:
            pass

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        clip = QPainterPath(); clip.addRoundedRect(QRectF(0, 0, w, h), 8, 8); p.setClipPath(clip)
        p.fillRect(0, 0, w, h, QColor(222, 230, 222))
        plan = self._plan
        p.save(); p.translate(self._off)                  # во время перетаскивания сдвигаем уже загруженное
        if plan:
            for (tx, ty), pm in self._tiles.items():
                p.drawPixmap(int(round(tx * geo.TILE - plan["ox"])), int(round(ty * geo.TILE - plan["oy"])), pm)
            xy = plan["xy"]
            if len(xy) > 1:
                line = QPolygonF([QPointF(x, y) for x, y in xy])
                p.setBrush(Qt.BrushStyle.NoBrush)
                for color, width in ((QColor(255, 255, 255, 230), 7), (QColor(205, 60, 40), 4)):
                    p.setPen(QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)); p.drawPolyline(line)
            f = QFont(p.font()); f.setPixelSize(11); f.setBold(True); p.setFont(f)
            for i, (x, y) in enumerate(xy, 1):
                p.setPen(QPen(QColor(255, 255, 255), 2))
                p.setBrush(QColor(35, 120, 60) if i == 1 else QColor(30, 90, 170))
                p.drawEllipse(QPointF(x, y), 10, 10)
                p.setPen(QColor(255, 255, 255)); p.drawText(QRectF(x - 10, y - 10, 20, 20), int(Qt.AlignmentFlag.AlignCenter), str(i))
        p.restore()
        if self._msg:
            p.fillRect(0, h // 2 - 24, w, 48, QColor(255, 255, 255, 215))
            p.setPen(QColor(40, 55, 40))
            p.drawText(QRectF(10, h // 2 - 24, w - 20, 48), int(Qt.AlignmentFlag.AlignCenter) | int(Qt.TextFlag.TextWordWrap), self._msg)
        f = QFont(p.font()); f.setPixelSize(10); f.setBold(False); p.setFont(f)          # обязательная атрибуция OSM
        text = tr("map_attr")
        tw = p.fontMetrics().horizontalAdvance(text) + 10
        p.fillRect(w - tw, h - 16, tw, 16, QColor(255, 255, 255, 190))
        p.setPen(QColor(60, 60, 60)); p.drawText(QRectF(w - tw, h - 16, tw, 16), int(Qt.AlignmentFlag.AlignCenter), text)


class MapDialog(QDialog):

    def __init__(self, route_id, title="", parent=None):
        super().__init__(parent)
        self.setWindowTitle(title or tr("map")); self.resize(1000, 700)
        lay = QVBoxLayout(self)
        self.map = MapView(500, 360, flexible=True); lay.addWidget(self.map, 1)
        row = QHBoxLayout(); row.setSpacing(8)
        row.addWidget(button("+", lambda: self.map.zoom_by(1), min_width=44)); row.addWidget(button("−", lambda: self.map.zoom_by(-1), min_width=44))
        row.addWidget(button(tr("map_fit"), lambda: self.map.load(route_id)))
        row.addWidget(hint_label(tr("map_help"))); row.addStretch()
        row.addWidget(button(tr("close"), self.accept)); lay.addLayout(row)
        self.map.load(route_id)


# погода
class WeatherBox(QFrame):

    def __init__(self):
        super().__init__()
        self.setObjectName("glass")
        lay = QVBoxLayout(self); lay.setContentsMargins(14, 10, 14, 10)
        self.label = QLabel(tr("weather_loading")); self.label.setWordWrap(True); self.label.setTextFormat(Qt.TextFormat.RichText)
        lay.addWidget(self.label)
        self._token = 0

    def load(self, tour_id):
        self._token += 1
        tok = self._token
        tasks.run_async(geo.tour_weather, tour_id, on_done=lambda r: self._show(tok, r), on_fail=lambda m: self._set(tok, html.escape(m)))

    def _set(self, tok, text):
        try:
            if tok == self._token:
                self.label.setText(text)
        except RuntimeError:
            pass

    def _show(self, tok, w):
        if not w.get("ok"):
            return self._set(tok, html.escape(tr("weather_err_" + w.get("err", "network"))))
        c, e = w["current"], html.escape
        deg = lambda t: f"{t:+.0f}°C"         
        place = f" ({e(w['place'])})" if w.get("place") else ""
        parts = [f"<b>{e(tr('weather'))}</b> · {e(tr('weather_now'))}{place}: <b>{deg(c['temp'])}</b>, {e(str(c['desc']))}"]
        extra = []
        if c.get("feels") is not None:
            extra.append(f"{tr('weather_feels')} {deg(c['feels'])}")
        if c.get("wind") is not None:
            extra.append(f"{tr('weather_wind')} {c['wind']:.0f} {tr('wind_unit')}")
        if c.get("humidity") is not None:
            extra.append(f"{tr('weather_humidity')} {c['humidity']}%")
        if extra:
            parts.append(e("; ".join(extra)))
        if w.get("forecast"):
            parts.append(f"<b>{e(tr('weather_forecast'))}:</b>")
            parts += [f"{e(i18n.fmt_date(d['date']))}: {d['tmin']:+.0f}…{d['tmax']:+.0f}°C, {e(d['desc'])}" for d in w["forecast"]]
        if w.get("source") == "stale":
            parts.append(f"<span style='color:#ffd76a'>{e(tr('weather_stale'))}</span>")
        self._set(tok, "<br>".join(parts))
