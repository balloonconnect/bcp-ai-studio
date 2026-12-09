"""Loupe image view: fit-to-window or 100%, click to zoom on a point, drag to pan.
Shows the thumbnail instantly, then swaps in the sharp preview (and the full image at 100%) when loaded."""
from __future__ import annotations

import logging

from PySide6.QtCore import QObject, QPointF, QRectF, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPixmap
from PySide6.QtWidgets import QWidget

from bcp_studio.core.previews import ensure_preview, open_full
from bcp_studio.ui.library.delegate import THUMBS, paint_marks
from bcp_studio.ui.theme import C, font_family

log = logging.getLogger("bcp.loupe")

FIT, ACTUAL = "fit", "100"


class _Signals(QObject):
    loaded = Signal(int, str, QImage)   # photo_id, kind ("preview" | "full"), image
    failed = Signal(int, str, str)


class _Load(QRunnable):
    def __init__(self, sig: _Signals, photo, kind: str):
        super().__init__()
        self.sig, self.photo, self.kind = sig, photo, kind

    def run(self):
        ph = self.photo
        try:
            if self.kind == "preview":
                img = QImage(str(ensure_preview(ph.id, ph.file_path, ph.orientation)))
            else:
                im = open_full(ph.file_path, ph.orientation)
                data = im.tobytes("raw", "RGB")
                img = QImage(data, im.width, im.height, im.width * 3, QImage.Format_RGB888).copy()
            if img.isNull():
                raise OSError("image could not be decoded")
        except Exception as e:
            log.warning("Loading %s for %s failed: %s", self.kind, ph.file_path, e)
            self._emit(self.sig.failed, ph.id, self.kind, str(e))
            return
        self._emit(self.sig.loaded, ph.id, self.kind, img)

    @staticmethod
    def _emit(signal, *args):
        try:
            signal.emit(*args)
        except RuntimeError:  # the window closed while this photo was loading - nothing to update
            pass


class PreviewLoader(QObject):
    """One shared pool: 2 threads, newest request wins. Keeps the last few previews in memory."""

    loaded = Signal(int, str, QImage)
    failed = Signal(int, str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(2)
        self._sig = _Signals()
        self._sig.loaded.connect(self._done)
        self._sig.failed.connect(self.failed)
        self._pending: set[tuple[int, str]] = set()
        self._mem: dict[int, QImage] = {}
        self._order: list[int] = []

    def shutdown(self) -> None:
        """Drop queued loads and wait briefly for running ones (called when the window closes)."""
        self.pool.clear()
        self.pool.waitForDone(3000)

    def cached(self, photo_id: int) -> QImage | None:
        return self._mem.get(photo_id)

    def request(self, photo, kind: str = "preview", priority: int = 0) -> None:
        key = (photo.id, kind)
        if key in self._pending or (kind == "preview" and photo.id in self._mem):
            return
        self._pending.add(key)
        self.pool.start(_Load(self._sig, photo, kind), priority)

    def _done(self, pid: int, kind: str, img: QImage) -> None:
        self._pending.discard((pid, kind))
        if kind == "preview":
            self._mem[pid] = img
            self._order.append(pid)
            while len(self._order) > 12:
                self._mem.pop(self._order.pop(0), None)
        self.loaded.emit(pid, kind, img)


class ImageView(QWidget):
    view_changed = Signal(str, float, float)   # mode, centre x/y as 0-1 of the image (for compare sync)
    clicked = Signal()

    def __init__(self, loader: PreviewLoader, background: str = C.BG_PRIMARY, parent=None):
        super().__init__(parent)
        self.loader = loader
        self.bg = QColor(background)
        self.photo = None
        self.pix: QPixmap | None = None
        self.full: QPixmap | None = None
        self.mode = FIT
        self.center = QPointF(0.5, 0.5)
        self.status = ""
        self.caption = ""
        self._drag: QPointF | None = None
        self._moved = False
        self.setMouseTracking(True)
        self.setCursor(Qt.CrossCursor)
        self.setMinimumSize(200, 150)
        loader.loaded.connect(self._on_loaded)
        loader.failed.connect(self._on_failed)

    # --- content -----------------------------------------------------
    def set_photo(self, photo, keep_view: bool = False) -> None:
        self.photo = photo
        self.full = None
        if not keep_view:
            self.mode = FIT
            self.center = QPointF(0.5, 0.5)
        if photo is None:
            self.pix = None
            self.update()
            return
        img = self.loader.cached(photo.id)
        if img is not None:
            self.pix = QPixmap.fromImage(img)
            self.status = ""
        else:
            self.pix = THUMBS.get(photo.id)
            self.status = "Loading preview…"
            self.loader.request(photo, "preview", priority=10)
        if self.mode == ACTUAL:
            self._request_full()
        self.update()

    def prefetch(self, photos) -> None:
        for ph in photos:
            if ph is not None:
                self.loader.request(ph, "preview", priority=0)

    def _request_full(self) -> None:
        if self.photo and self.full is None:
            self.status = "Loading 100%…"
            self.loader.request(self.photo, "full", priority=20)

    def _on_loaded(self, pid: int, kind: str, img: QImage) -> None:
        if not self.photo or pid != self.photo.id:
            return
        if kind == "preview":
            self.pix = QPixmap.fromImage(img)
        else:
            self.full = QPixmap.fromImage(img)
        self.status = ""
        self.update()

    def _on_failed(self, pid: int, kind: str, err: str) -> None:
        if self.photo and pid == self.photo.id:
            self.status = "Couldn't open this photo" if kind == "preview" else "100% view unavailable"
            self.update()

    # --- zoom --------------------------------------------------------
    def toggle_zoom(self, at: QPointF | None = None) -> None:
        if self.mode == FIT:
            if at is not None and (r := self._image_rect()) is not None and r.contains(at):
                self.center = QPointF((at.x() - r.left()) / r.width(), (at.y() - r.top()) / r.height())
            self.mode = ACTUAL
            self._request_full()
        else:
            self.mode = FIT
        self.update()
        self.view_changed.emit(self.mode, self.center.x(), self.center.y())

    def set_view(self, mode: str, cx: float, cy: float) -> None:
        """Used by compare to mirror the other side's zoom without re-emitting."""
        changed = mode != self.mode
        self.mode, self.center = mode, QPointF(cx, cy)
        if changed and mode == ACTUAL:
            self._request_full()
        self.update()

    def _natural_size(self):
        """Full image size in pixels (falls back to the catalog's width/height)."""
        if self.full:
            return self.full.width(), self.full.height()
        if self.photo and self.photo.width and self.photo.height and self.pix:
            # EXIF size is the sensor size; match its orientation to the upright preview
            big, small = max(self.photo.width, self.photo.height), min(self.photo.width, self.photo.height)
            return (big, small) if self.pix.width() >= self.pix.height() else (small, big)
        if self.pix:
            return self.pix.width(), self.pix.height()
        return 1, 1

    def _image_rect(self) -> QRectF | None:
        src = self.full if (self.mode == ACTUAL and self.full) else self.pix
        if src is None:
            return None
        W, H = self.width(), self.height()
        if self.mode == FIT:
            iw, ih = src.width(), src.height()
            s = min((W - 24) / iw, (H - 24) / ih)
            w, h = iw * s, ih * s
            return QRectF((W - w) / 2, (H - h) / 2, w, h)
        nw, nh = self._natural_size()
        dpr = self.devicePixelRatioF()
        w, h = nw / dpr, nh / dpr
        x = W / 2 - self.center.x() * w
        y = H / 2 - self.center.y() * h
        if w <= W:
            x = (W - w) / 2
        if h <= H:
            y = (H - h) / 2
        return QRectF(x, y, w, h)

    # --- painting ----------------------------------------------------
    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), self.bg)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = self._image_rect()
        if r is not None:
            src = self.full if (self.mode == ACTUAL and self.full) else self.pix
            p.drawPixmap(r, src, QRectF(src.rect()))
        elif self.photo is None:
            p.setPen(QColor(C.TEXT_DISABLED))
            p.drawText(self.rect(), Qt.AlignCenter, "No photo selected")
        p.setFont(QFont(font_family(), 9))
        if self.status:
            self._pill(p, self.status, Qt.AlignTop | Qt.AlignRight)
        if self.mode == ACTUAL:
            self._pill(p, "100%", Qt.AlignTop | Qt.AlignLeft)
        if self.caption:
            self._pill(p, self.caption, Qt.AlignBottom | Qt.AlignLeft)
        if self.photo is not None and (self.photo.rating or self.photo.flag or self.photo.color_label):
            w, h = 112, 26
            box = QRectF(self.width() - w - 12, self.height() - h - 12, w, h)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 150))
            p.drawRoundedRect(box, h / 2, h / 2)
            p.setRenderHint(QPainter.Antialiasing)
            paint_marks(p, self.photo, box.adjusted(10, 0, -10, 0).toRect(), show_empty=bool(self.photo.rating))
        p.end()

    def _pill(self, p: QPainter, text: str, align) -> None:
        fm = p.fontMetrics()
        w, h = fm.horizontalAdvance(text) + 16, fm.height() + 8
        x = 12 if align & Qt.AlignLeft else self.width() - w - 12
        y = 12 if align & Qt.AlignTop else self.height() - h - 12
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 150))
        p.drawRoundedRect(QRectF(x, y, w, h), h / 2, h / 2)
        p.setPen(QColor(C.TEXT))
        p.drawText(QRectF(x, y, w, h), Qt.AlignCenter, text)

    # --- mouse -------------------------------------------------------
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = e.position()
            self._moved = False

    def mouseMoveEvent(self, e):
        if self._drag is not None and self.mode == ACTUAL:
            d = e.position() - self._drag
            if abs(d.x()) + abs(d.y()) > 3:
                self._moved = True
            r = self._image_rect()
            if r and r.width() and r.height():
                self.center = QPointF(min(max(self.center.x() - d.x() / r.width(), 0), 1),
                                      min(max(self.center.y() - d.y() / r.height(), 0), 1))
                self._drag = e.position()
                self.update()
                self.view_changed.emit(self.mode, self.center.x(), self.center.y())
        self.setCursor(Qt.OpenHandCursor if self.mode == ACTUAL else Qt.CrossCursor)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self._drag is not None:
            if not self._moved:
                self.toggle_zoom(e.position())
                self.clicked.emit()
            self._drag = None

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            want = ACTUAL if e.angleDelta().y() > 0 else FIT
            if want != self.mode:
                self.toggle_zoom(e.position())
            e.accept()
        else:
            e.ignore()
