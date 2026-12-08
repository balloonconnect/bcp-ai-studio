"""Small building blocks that mirror the Figma components (Button, Card, Empty state, Toast)."""
from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QSize, Qt, QTimer
from PySide6.QtWidgets import (
    QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from bcp_studio.ui.icons import icon, pixmap
from bcp_studio.ui.theme import C


def label(text: str = "", role: str | None = None, wrap: bool = False) -> QLabel:
    lb = QLabel(text)
    if role:
        lb.setProperty("role", role)
    lb.setWordWrap(wrap)
    lb.setTextInteractionFlags(Qt.NoTextInteraction)
    return lb


def button(text: str, role: str = "secondary", icon_name: str | None = None, tip: str | None = None) -> QPushButton:
    b = QPushButton(text)
    b.setProperty("role", role)
    b.setCursor(Qt.PointingHandCursor)
    if icon_name:
        color = C.TEXT_ON_ACCENT if role == "primary" else (C.ACCENT if role == "link" else C.TEXT)
        b.setIcon(icon(icon_name, color))
        b.setIconSize(QSize(16, 16))
    if tip:
        b.setToolTip(tip)
    return b


def icon_button(name: str, tip: str, size: int = 32) -> QPushButton:
    b = QPushButton()
    b.setProperty("role", "ghost")
    b.setIcon(icon(name, C.TEXT_SECONDARY))
    b.setIconSize(QSize(18, 18))
    b.setFixedSize(size, size)
    b.setToolTip(tip)
    b.setCursor(Qt.PointingHandCursor)
    return b


def icon_label(name: str, color: str = C.TEXT_SECONDARY, size: int = 18) -> QLabel:
    lb = QLabel()
    lb.setPixmap(pixmap(name, color, size))
    lb.setFixedSize(size, size)
    return lb


class Card(QFrame):
    def __init__(self, role: str = "card", padding: int = 16, spacing: int = 8, parent: QWidget | None = None):
        super().__init__(parent)
        self.setProperty("role", role)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(padding, padding, padding, padding)
        self.lay.setSpacing(spacing)


class StatCard(Card):
    """Dashboard stat tile: caption, big number, one quiet line."""

    def __init__(self, caption: str, value: str, note: str):
        super().__init__(padding=16, spacing=4)
        self.caption = label(caption, "caption")
        self.value = label(value, "stat")
        self.note = label(note, "caption")
        for w in (self.caption, self.value, self.note):
            self.lay.addWidget(w)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)


class EmptyState(Card):
    """Dashed card with an icon, a title, one line and an optional action."""

    def __init__(self, icon_name: str, title: str, text: str, action: QPushButton | None = None):
        super().__init__(role="empty", padding=40, spacing=10)
        self.lay.setAlignment(Qt.AlignCenter)
        badge = QLabel()
        badge.setFixedSize(48, 48)
        badge.setAlignment(Qt.AlignCenter)
        badge.setPixmap(pixmap(icon_name, C.ACCENT, 24))
        badge.setStyleSheet(f"background:{C.ACCENT_SUBTLE}; border-radius:24px;")
        self.lay.addWidget(badge, 0, Qt.AlignHCenter)
        t = label(title, "h18")
        t.setAlignment(Qt.AlignCenter)
        self.lay.addWidget(t)
        d = label(text, "muted", wrap=True)
        d.setAlignment(Qt.AlignCenter)
        d.setFixedWidth(460)  # fixed width lets the wrapped text report its true height
        self.lay.addWidget(d, 0, Qt.AlignHCenter)
        if action:
            self.lay.addSpacing(6)
            self.lay.addWidget(action, 0, Qt.AlignHCenter)


class Toast(QLabel):
    """Bottom-centre message that fades out; used for 'coming in Stage N' notes and confirmations."""

    def __init__(self, host: QWidget):
        super().__init__(host)
        self.setStyleSheet(
            f"background:{C.BG_ELEVATED}; color:{C.TEXT}; border:1px solid {C.BORDER_STRONG};"
            f"border-left:3px solid {C.ACCENT}; border-radius:6px; padding:10px 16px;"
        )
        self.hide()
        self._fx = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._fx)
        self._anim = QPropertyAnimation(self._fx, b"opacity", self)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.finished.connect(lambda: self._fx.opacity() < 0.05 and self.hide())
        self._timer = QTimer(self, singleShot=True, timeout=self._fade)

    def show_message(self, text: str, ms: int = 2600) -> None:
        self.setText(text)
        self.adjustSize()
        host = self.parentWidget()
        self.move((host.width() - self.width()) // 2, host.height() - self.height() - 32)
        self._anim.stop()
        self._fx.setOpacity(1.0)
        self.show()
        self.raise_()
        self._timer.start(ms)

    def _fade(self) -> None:
        self._anim.setDuration(400)
        self._anim.setStartValue(1.0)
        self._anim.setEndValue(0.0)
        self._anim.start()


def hbox(*widgets, spacing: int = 8, margins=(0, 0, 0, 0)) -> QHBoxLayout:
    lay = QHBoxLayout()
    lay.setSpacing(spacing)
    lay.setContentsMargins(*margins)
    for w in widgets:
        if w is None:
            lay.addStretch(1)
        elif isinstance(w, int):
            lay.addSpacing(w)
        else:
            lay.addWidget(w)
    return lay
