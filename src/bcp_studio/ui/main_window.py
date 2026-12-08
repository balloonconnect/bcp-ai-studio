"""Main window: top bar + sidebar + page stack. Every screen is reached through `go(key)`."""
from __future__ import annotations

import logging

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QHBoxLayout, QMainWindow, QStackedWidget, QVBoxLayout, QWidget

from bcp_studio import APP_NAME
from bcp_studio.core.settings import Settings
from bcp_studio.ui.navigation import BY_KEY, NAV
from bcp_studio.ui.pages.base import Page
from bcp_studio.ui.pages.coming_soon import ComingSoonPage
from bcp_studio.ui.pages.dashboard import DashboardPage
from bcp_studio.ui.pages.projects import ProjectsPage
from bcp_studio.ui.pages.settings_page import SettingsPage
from bcp_studio.ui.widgets.common import Toast
from bcp_studio.ui.widgets.sidebar import Sidebar
from bcp_studio.ui.widgets.top_bar import TopBar

log = logging.getLogger("bcp.ui")


class MainWindow(QMainWindow):
    def __init__(self, settings: Settings):
        super().__init__()
        self.settings = settings
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(1100, 700)
        self.resize(1440, 900)

        root = QWidget()
        root.setObjectName("Root")
        v = QVBoxLayout(root)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        self.top = TopBar()
        v.addWidget(self.top)
        h = QHBoxLayout()
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        self.sidebar = Sidebar()
        self.stack = QStackedWidget()
        h.addWidget(self.sidebar)
        h.addWidget(self.stack, 1)
        v.addLayout(h, 1)
        self.setCentralWidget(root)
        self.toast = Toast(root)

        # pages
        self.pages: dict[str, Page] = {}
        self.settings_page = SettingsPage(settings)
        for page in [DashboardPage(settings), ProjectsPage(settings), self.settings_page]:
            self._add_page(page)
        for e in NAV:
            if e.key not in self.pages:
                self._add_page(ComingSoonPage(e))

        # wiring
        self.sidebar.navigate.connect(self.go)
        self.sidebar.collapse_toggled.connect(self._on_collapse)
        self.settings_page.saved.connect(self.refresh_identity)
        self.top.search_submitted.connect(lambda t: t and self.show_toast("Search arrives with the library in Stage 2"))
        self.top.notifications_clicked.connect(lambda: self.show_toast("No notifications yet"))
        self.top.avatar_clicked.connect(lambda: self.go("settings"))

        QShortcut(QKeySequence("Ctrl+K"), self, activated=self.top.search.setFocus)
        QShortcut(QKeySequence("Ctrl+,"), self, activated=lambda: self.go("settings"))
        QShortcut(QKeySequence("["), self, activated=lambda: self.sidebar.set_collapsed(not self.sidebar.collapsed, True))
        for i, e in enumerate(NAV[:9], start=1):
            QShortcut(QKeySequence(f"Ctrl+{i}"), self, activated=lambda k=e.key: self.go(k))

        self.sidebar.set_collapsed(settings.sidebar_collapsed)
        if settings.window_geometry:
            self.restoreGeometry(QByteArray.fromBase64(settings.window_geometry.encode()))
        self.refresh_identity()
        self.go(settings.last_page if settings.last_page in self.pages else "dashboard")

    def _add_page(self, page: Page) -> None:
        page.toast.connect(self.show_toast)
        page.navigate.connect(self.go)
        self.pages[page.key] = page
        self.stack.addWidget(page)

    # --- actions ---------------------------------------------------
    def go(self, key: str) -> None:
        page = self.pages.get(key)
        if page is None:
            log.warning("Unknown page %s", key)
            return
        self.stack.setCurrentWidget(page)
        self.sidebar.select(key)
        page.on_show()
        self.settings.last_page = key
        entry = BY_KEY.get(key)
        self.setWindowTitle(f"{entry.title} · {APP_NAME}" if entry and key != "dashboard" else APP_NAME)

    def current_key(self) -> str:
        return self.stack.currentWidget().key

    def show_toast(self, text: str) -> None:
        self.toast.show_message(text)

    def refresh_identity(self) -> None:
        s = self.settings
        self.top.set_identity(s.studio_name, s.initials, s.photographer_name)
        self.sidebar.storage.refresh(s.projects_dir)
        cur = self.stack.currentWidget()
        if isinstance(cur, Page):
            cur.on_show()

    def _on_collapse(self, collapsed: bool) -> None:
        self.settings.sidebar_collapsed = collapsed

    def closeEvent(self, e) -> None:
        self.settings.window_geometry = bytes(self.saveGeometry().toBase64()).decode()
        try:
            self.settings.save()
        except OSError:
            log.exception("Could not save settings on close")
        super().closeEvent(e)
