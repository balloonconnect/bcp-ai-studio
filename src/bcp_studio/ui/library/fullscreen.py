"""Fullscreen viewer (Figma 28:3492): black background, the photo and its marks, nothing else."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QVBoxLayout, QWidget

from bcp_studio.ui.library.image_view import ImageView, PreviewLoader


class FullscreenView(QWidget):
    def __init__(self, loader: PreviewLoader, on_close):
        super().__init__(None, Qt.Window | Qt.FramelessWindowHint)
        self.setWindowTitle("BCP AI Studio · Fullscreen")
        self.setStyleSheet("background:#000;")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.view = ImageView(loader, background="#000000")
        lay.addWidget(self.view)
        self._on_close = on_close

    def closeEvent(self, e):
        self._on_close()
        super().closeEvent(e)
