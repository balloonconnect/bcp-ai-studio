"""Top bar (Figma component App/Top Bar): logo, studio switcher, search, AI status, notifications, avatar."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QWidget

from bcp_studio.ui.icons import pixmap
from bcp_studio.ui.theme import C
from bcp_studio.ui.widgets.common import icon_button, icon_label, label


class SearchField(QLineEdit):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Search")
        self.setPlaceholderText("Search photos, people, projects")
        self.setFocusPolicy(Qt.ClickFocus)  # don't grab focus at startup; Ctrl+K focuses it
        self.setFixedWidth(270)
        self.setClearButtonEnabled(True)
        ic = QLabel(self)
        ic.setPixmap(pixmap("search", C.TEXT_SECONDARY, 16))
        ic.setAttribute(Qt.WA_TransparentForMouseEvents)
        ic.move(9, 9)
        self.kbd = QLabel("Ctrl K", self)
        self.kbd.setObjectName("Kbd")
        self.kbd.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.textChanged.connect(lambda t: self.kbd.setVisible(not t))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.kbd.adjustSize()
        self.kbd.move(self.width() - self.kbd.width() - 10, (self.height() - self.kbd.height()) // 2)


class TopBar(QFrame):
    search_submitted = Signal(str)
    notifications_clicked = Signal()
    avatar_clicked = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("TopBar")
        self.setFixedHeight(48)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 0, 14, 0)
        lay.setSpacing(10)

        mark = QLabel("B")
        mark.setObjectName("AppMark")
        mark.setAlignment(Qt.AlignCenter)
        mark.setFixedSize(24, 24)
        name = QLabel("BCP AI Studio")
        name.setObjectName("AppName")
        div = QFrame()
        div.setObjectName("TopDivider")
        div.setFixedSize(1, 20)

        self.studio = label("Balloon Connect Photography")
        studio_box = QHBoxLayout()
        studio_box.setSpacing(6)
        studio_box.addWidget(icon_label("folder", C.TEXT_SECONDARY, 16))
        studio_box.addWidget(self.studio)

        lay.addWidget(mark)
        lay.addWidget(name)
        lay.addSpacing(4)
        lay.addWidget(div)
        lay.addSpacing(4)
        lay.addLayout(studio_box)
        lay.addStretch(1)

        self.search = SearchField()
        self.search.returnPressed.connect(lambda: self.search_submitted.emit(self.search.text()))
        lay.addWidget(self.search)

        self.ai_status = QLabel("AI idle")
        self.ai_status.setObjectName("AiStatus")
        self.ai_status.setToolTip("Background AI jobs appear here from Stage 3")
        self.ai_status.setFixedHeight(30)
        self.search.setFixedHeight(32)
        lay.addWidget(self.ai_status)

        self.bell = icon_button("bell", "Notifications")
        self.bell.clicked.connect(self.notifications_clicked)
        lay.addWidget(self.bell)

        self.avatar = QLabel("B")
        self.avatar.setObjectName("Avatar")
        self.avatar.setAlignment(Qt.AlignCenter)
        self.avatar.setFixedSize(30, 30)
        self.avatar.setCursor(Qt.PointingHandCursor)
        self.avatar.mousePressEvent = lambda e: self.avatar_clicked.emit()
        lay.addWidget(self.avatar)

    def set_identity(self, studio: str, initials: str, name: str) -> None:
        self.studio.setText(studio or "My studio")
        self.avatar.setText(initials)
        self.avatar.setToolTip(name or "Set your name in Settings")
