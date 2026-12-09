from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QScrollArea, QVBoxLayout, QWidget


class Page(QScrollArea):
    """Scrollable page with the standard 32 px gutters. Pages ask the window for things through signals."""

    toast = Signal(str)
    navigate = Signal(str)

    key = ""

    def __init__(self, parent: QWidget | None = None, scroll: bool = True):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        if not scroll:  # page fills the window exactly (library views scroll inside themselves)
            self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        inner.setObjectName("Page")
        self.body = QVBoxLayout(inner)
        self.body.setContentsMargins(32, 24, 32, 32)
        self.body.setSpacing(16)
        self.setWidget(inner)

    def on_show(self) -> None:
        """Called each time the page becomes visible."""
