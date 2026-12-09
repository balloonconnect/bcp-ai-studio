"""Draws one photo cell (Figma component Photo Thumbnail): image, stars, pick/reject flag, colour label.
Thumbnails load lazily from the disk cache the first time a cell is painted."""
from __future__ import annotations

from collections import OrderedDict

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QStyle, QStyledItemDelegate

from bcp_studio.core.thumbs import thumb_path
from bcp_studio.ui.library.model import AI_ROLE, FLAG_PICK, FLAG_REJECT, PHOTO_ROLE
from bcp_studio.ui.theme import C, font_family

LABEL_COLORS = {"red": C.LABEL_RED, "yellow": C.LABEL_YELLOW, "green": C.LABEL_GREEN,
                "blue": C.LABEL_BLUE, "purple": C.LABEL_PURPLE}


class ThumbCache:
    """Small LRU of decoded thumbnails so scrolling 3,000 photos doesn't re-read the disk."""

    def __init__(self, limit: int = 1500):
        self.limit = limit
        self._d: OrderedDict[int, QPixmap] = OrderedDict()

    def get(self, photo_id: int) -> QPixmap | None:
        px = self._d.get(photo_id)
        if px is not None:
            self._d.move_to_end(photo_id)
            return px
        p = thumb_path(photo_id)
        if not p.exists():
            return None
        px = QPixmap(str(p))
        if px.isNull():
            return None
        self._d[photo_id] = px
        if len(self._d) > self.limit:
            self._d.popitem(last=False)
        return px

    def drop(self, photo_id: int) -> None:
        self._d.pop(photo_id, None)


THUMBS = ThumbCache()


def star_path(cx: float, cy: float, r: float) -> QPolygonF:
    import math

    pts = []
    for i in range(10):
        rad = r if i % 2 == 0 else r * 0.45
        a = -math.pi / 2 + i * math.pi / 5
        pts.append(QPointF(cx + rad * math.cos(a), cy + rad * math.sin(a)))
    return QPolygonF(pts)


def paint_marks(p: QPainter, photo, rect: QRect, show_empty: bool = False) -> None:
    """Stars at left, colour label + flag at right, inside `rect` (one text line high)."""
    y = rect.center().y()
    x = rect.left()
    if photo.rating or show_empty:
        for i in range(5):
            on = i < photo.rating
            if not on and not show_empty:
                continue
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(C.ACCENT if on else C.BORDER_STRONG))
            p.drawPolygon(star_path(x + 6 + i * 13, y, 5.2))
    xr = rect.right()
    if photo.flag:
        col = QColor(C.SUCCESS if photo.flag == FLAG_PICK else C.ERROR)
        p.setPen(QPen(col, 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        if photo.flag == FLAG_PICK:
            path = QPainterPath(QPointF(xr - 11, y))
            path.lineTo(xr - 7, y + 4)
            path.lineTo(xr - 1, y - 4)
            p.drawPath(path)
        else:
            p.drawLine(QPointF(xr - 10, y - 4), QPointF(xr - 2, y + 4))
            p.drawLine(QPointF(xr - 2, y - 4), QPointF(xr - 10, y + 4))
        xr -= 18
    if photo.color_label in LABEL_COLORS:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(LABEL_COLORS[photo.color_label]))
        p.drawRoundedRect(QRectF(xr - 10, y - 5, 10, 10), 2, 2)


AI_COLORS = {"pick": C.SUCCESS, "check": C.WARNING, "reject": C.ERROR}
AI_WORDS = {"pick": "Pick", "check": "Check", "reject": "Reject"}


def paint_ai_badge(p: QPainter, ai: dict, area: QRect, font: QFont) -> None:
    """Coloured pill in the photo's top-left corner: AI suggestion + confidence, and burst position."""
    s = ai.get("suggestion")
    if s not in AI_COLORS:
        return
    p.setFont(font)
    text = f"{AI_WORDS[s]} {round((ai.get('confidence') or 0) * 100)}%"
    if ai.get("group_size", 1) > 1 and ai.get("is_best"):
        text += f" · best of {ai['group_size']}"
    fm = p.fontMetrics()
    w, h = fm.horizontalAdvance(text) + 18, fm.height() + 6
    box = QRectF(area.left() + 6, area.top() + 6, w, h)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(17, 19, 21, 215))
    p.drawRoundedRect(box, h / 2, h / 2)
    p.setBrush(QColor(AI_COLORS[s]))
    p.drawEllipse(QPointF(box.left() + 9, box.center().y()), 3, 3)
    p.setPen(QColor(C.TEXT))
    p.drawText(box.adjusted(15, 0, -3, 0), Qt.AlignVCenter | Qt.AlignLeft, text)


class PhotoDelegate(QStyledItemDelegate):
    def __init__(self, cell: QSize, show_name: bool = True, parent=None, show_ai: bool = False):
        super().__init__(parent)
        self.cell = cell
        self.show_name = show_name
        self.show_ai = show_ai
        self.font = QFont(font_family(), 9)

    def set_cell(self, cell: QSize) -> None:
        self.cell = cell

    def sizeHint(self, option, index) -> QSize:
        return self.cell

    def paint(self, p: QPainter, opt, index) -> None:
        photo = index.data(PHOTO_ROLE)
        if photo is None:
            return
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = opt.rect.adjusted(3, 3, -3, -3)
        selected = bool(opt.state & QStyle.State_Selected)
        current = bool(opt.state & QStyle.State_HasFocus)
        hover = bool(opt.state & QStyle.State_MouseOver)

        # cell background
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(C.BG_ELEVATED if selected else (C.BG_PANEL if hover else C.BG_SECONDARY)))
        p.drawRoundedRect(r, 6, 6)

        footer = 20 if self.show_name else 18
        img_area = r.adjusted(6, 6, -6, -footer - 4)
        px = THUMBS.get(photo.id)
        if photo.flag == FLAG_REJECT:
            p.setOpacity(0.35)
        if px:
            s = px.size().scaled(img_area.size(), Qt.KeepAspectRatio)
            target = QRect(0, 0, s.width(), s.height())
            target.moveCenter(img_area.center())
            p.drawPixmap(target, px)
        else:
            p.setBrush(QColor(C.BG_PRIMARY))
            p.drawRoundedRect(img_area, 4, 4)
            p.setPen(QColor(C.TEXT_DISABLED))
            p.setFont(self.font)
            p.drawText(img_area, Qt.AlignCenter, "…")
        p.setOpacity(1.0)
        if self.show_ai and (ai := index.data(AI_ROLE)):
            paint_ai_badge(p, ai, img_area, self.font)

        foot = QRect(r.left() + 8, r.bottom() - footer, r.width() - 16, footer - 2)
        if self.show_name:
            p.setFont(self.font)
            p.setPen(QColor(C.TEXT if selected else C.TEXT_SECONDARY))
            name_w = foot.width() - (72 if photo.rating else 0) - (36 if (photo.flag or photo.color_label) else 0)
            name = p.fontMetrics().elidedText(photo.original_name, Qt.ElideMiddle, max(name_w, 40))
            text_col = QColor(C.TEXT if selected else C.TEXT_SECONDARY)
            if photo.rating:
                paint_marks(p, photo, foot)
                p.setPen(text_col)  # paint_marks leaves the flag colour on the pen
                p.drawText(foot.adjusted(70, 0, 0, 0), Qt.AlignVCenter | Qt.AlignLeft, name)
            else:
                p.setPen(text_col)
                p.drawText(foot, Qt.AlignVCenter | Qt.AlignLeft, name)
                paint_marks(p, photo, foot)
        else:
            paint_marks(p, photo, foot)

        if selected or current:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(C.ACCENT), 2 if current and selected else 1))
            p.drawRoundedRect(QRectF(r).adjusted(1, 1, -1, -1), 6, 6)
        p.restore()
