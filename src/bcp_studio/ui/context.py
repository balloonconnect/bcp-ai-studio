"""Shared app services handed to every page: settings, the catalog and the thumbnail service."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap

from bcp_studio.core.db import Catalog
from bcp_studio.core.settings import Settings
from bcp_studio.core.thumbs import thumb_path


@dataclass
class AppContext:
    settings: Settings
    catalog: Catalog
    thumbs: object  # ThumbService (kept loose so tests can pass a stub)

    @property
    def db_path(self) -> Path:
        return self.catalog.path


def cover_pixmap(photo_id: int | None, w: int, h: int) -> QPixmap | None:
    """Thumbnail cropped to fill w x h, or None if it isn't made yet."""
    if not photo_id:
        return None
    p = thumb_path(photo_id)
    if not p.exists():
        return None
    px = QPixmap(str(p))
    if px.isNull():
        return None
    px = px.scaled(w * 2, h * 2, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    x, y = (px.width() - w * 2) // 2, (px.height() - h * 2) // 2
    px = px.copy(x, y, w * 2, h * 2)
    px.setDevicePixelRatio(2.0)
    return px
