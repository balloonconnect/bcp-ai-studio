"""Main window: top bar + sidebar + page stack. Every screen is reached through `go(key)`."""
from __future__ import annotations

import logging

from PySide6.QtCore import QByteArray
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QHBoxLayout, QMainWindow, QStackedWidget, QVBoxLayout, QWidget

from bcp_studio import APP_NAME
from bcp_studio.ui.context import AppContext
from bcp_studio.ui.dialogs import ImportDialog, NewProjectDialog
from bcp_studio.ui.navigation import BY_KEY, NAV
from bcp_studio.ui.pages.base import Page
from bcp_studio.ui.pages.coming_soon import ComingSoonPage
from bcp_studio.ui.pages.culling import CullingPage
from bcp_studio.ui.pages.dashboard import DashboardPage
from bcp_studio.ui.pages.project_detail import ProjectPage
from bcp_studio.ui.pages.projects import ProjectsPage
from bcp_studio.ui.pages.settings_page import SettingsPage
from bcp_studio.ui.theme import C
from bcp_studio.ui.widgets.common import Toast
from bcp_studio.ui.widgets.sidebar import Sidebar
from bcp_studio.ui.widgets.top_bar import TopBar

log = logging.getLogger("bcp.ui")


class MainWindow(QMainWindow):
    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self.settings = ctx.settings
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
        self.dashboard = DashboardPage(ctx)
        self.projects_page = ProjectsPage(ctx)
        self.project_page = ProjectPage(ctx)
        self.settings_page = SettingsPage(ctx.settings)
        self.culling_page = CullingPage(ctx)
        for page in [self.dashboard, self.projects_page, self.project_page, self.culling_page, self.settings_page]:
            self._add_page(page)
        for e in NAV:
            if e.key not in self.pages:
                self._add_page(ComingSoonPage(e))

        # wiring
        self.sidebar.navigate.connect(self.go)
        self.sidebar.collapse_toggled.connect(self._on_collapse)
        self.settings_page.saved.connect(self.refresh_identity)
        for page in (self.dashboard, self.projects_page):
            page.open_project.connect(self.open_project)
            page.new_project.connect(self.new_project)
        self.dashboard.import_photos.connect(self._import_latest)
        self.project_page.import_requested.connect(self.import_into)
        self.project_page.back.connect(lambda: self.go("projects"))
        self.project_page.cull_requested.connect(self.cull_project)
        self.culling_page.open_in_library.connect(self._open_from_culling)
        self.culling_page.status.connect(self._ai_status)
        self.top.search_submitted.connect(lambda t: t and self.show_toast("Search arrives with the library in Stage 2"))
        self.top.notifications_clicked.connect(lambda: self.show_toast("No notifications yet"))
        self.top.avatar_clicked.connect(lambda: self.go("settings"))
        if hasattr(ctx.thumbs, "thumb_ready"):
            ctx.thumbs.thumb_ready.connect(self._thumb_ready)
            ctx.thumbs.queue_changed.connect(self._thumb_queue)

        QShortcut(QKeySequence("Ctrl+K"), self, activated=self.top.search.setFocus)
        QShortcut(QKeySequence("Ctrl+,"), self, activated=lambda: self.go("settings"))
        QShortcut(QKeySequence("Ctrl+N"), self, activated=self.new_project)
        QShortcut(QKeySequence("Ctrl+Shift+I"), self, activated=self._import_current)
        QShortcut(QKeySequence("["), self, activated=lambda: self.sidebar.set_collapsed(not self.sidebar.collapsed, True))
        for i, e in enumerate(NAV[:9], start=1):
            QShortcut(QKeySequence(f"Ctrl+{i}"), self, activated=lambda k=e.key: self.go(k))

        self.sidebar.set_collapsed(self.settings.sidebar_collapsed)
        if self.settings.window_geometry:
            self.restoreGeometry(QByteArray.fromBase64(self.settings.window_geometry.encode()))
        self.refresh_identity()
        start = self.settings.last_page if self.settings.last_page in self.pages and self.settings.last_page != "project" else "dashboard"
        self.go(start)

    def _add_page(self, page: Page) -> None:
        page.toast.connect(self.show_toast)
        page.navigate.connect(self.go)
        self.pages[page.key] = page
        self.stack.addWidget(page)

    # --- navigation --------------------------------------------------
    def go(self, key: str) -> None:
        page = self.pages.get(key)
        if page is None:
            log.warning("Unknown page %s", key)
            return
        self.stack.setCurrentWidget(page)
        self.sidebar.select("projects" if key == "project" else key)
        page.on_show()
        if key not in ("project",):
            self.settings.last_page = key
        entry = BY_KEY.get(key)
        self.setWindowTitle(f"{entry.title} · {APP_NAME}" if entry and key != "dashboard" else APP_NAME)

    def open_project(self, project_id: int) -> None:
        self.project_page.show_project(project_id)
        self.go("project")
        p = self.ctx.catalog.project(project_id)
        if p:
            self.setWindowTitle(f"{p.name} · {APP_NAME}")

    def cull_project(self, project_id: int) -> None:
        self.culling_page.project_id = project_id
        self.go("culling")

    def _open_from_culling(self, project_id: int, photo_id: int) -> None:
        self.open_project(project_id)
        page = self.project_page
        page.model.load(project_id)  # pick up flags set on the culling screen
        if photo_id:
            page.select_photo(photo_id)
            page.set_mode("loupe")

    def current_key(self) -> str:
        return self.stack.currentWidget().key

    # --- actions -----------------------------------------------------
    def new_project(self) -> None:
        d = NewProjectDialog(self.ctx, self)
        if d.exec() and d.project_id:
            self.open_project(d.project_id)
            self.show_toast("Project created")
            if d.import_next.isChecked():
                self.import_into(d.project_id)

    def import_into(self, project_id: int) -> None:
        d = ImportDialog(self.ctx, project_id, self)
        d.exec()
        if d.result and d.result.copied:
            self.open_project(project_id)
        elif self.current_key() in ("project", "projects", "dashboard"):
            self.stack.currentWidget().on_show()

    def _import_latest(self) -> None:
        projects = self.ctx.catalog.projects()
        if projects:
            self.import_into(projects[0].id)

    def _import_current(self) -> None:
        if self.current_key() == "project" and self.project_page.project_id:
            self.import_into(self.project_page.project_id)
        else:
            self._import_latest()

    def _thumb_ready(self, photo_id: int, project_id: int) -> None:
        if self.current_key() == "project":
            self.project_page.on_thumb_ready(photo_id, project_id)
        elif self.current_key() == "culling":
            self.culling_page.on_thumb_ready(photo_id, project_id)
        p = self.ctx.catalog.project(project_id)
        if p and p.cover_photo_id == photo_id and self.current_key() in ("dashboard", "projects"):
            self.stack.currentWidget().on_show()

    def _thumb_queue(self, left: int) -> None:
        self._thumbs_left = left
        self._refresh_ai_pill()

    def _ai_status(self, text: str) -> None:
        self._culling_text = text
        self._refresh_ai_pill()

    def _refresh_ai_pill(self) -> None:
        culling = getattr(self, "_culling_text", "")
        left = getattr(self, "_thumbs_left", 0)
        self.top.ai_status.setText(culling or (f"Thumbnails · {left:,} left" if left else "AI idle"))
        self.top.ai_status.setStyleSheet(f"color:{C.ACCENT}; border-color:{C.ACCENT};" if culling else "")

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
        self.project_page.loader.shutdown()
        if hasattr(self.ctx.thumbs, "stop"):
            self.ctx.thumbs.stop()
        super().closeEvent(e)
