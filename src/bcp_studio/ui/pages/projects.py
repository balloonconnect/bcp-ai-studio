"""Projects list (Figma page 07 · 28:24): search, one row per shoot, newest first."""
from __future__ import annotations

from datetime import date

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QSizePolicy, QVBoxLayout, QWidget

from bcp_studio.core.db import Project
from bcp_studio.core.media import human_bytes
from bcp_studio.ui.context import AppContext, cover_pixmap
from bcp_studio.ui.icons import pixmap
from bcp_studio.ui.pages.base import Page
from bcp_studio.ui.theme import C
from bcp_studio.ui.widgets.common import EmptyState, button, hbox, label

STATUS_COLORS = {"New": C.TEXT_SECONDARY, "Imported": C.INFO, "Culling": C.ACCENT, "Editing": C.ACCENT,
                 "Proofing": C.LABEL_PURPLE, "Delivered": C.SUCCESS}


def nice_date(iso: str) -> str:
    try:
        d = date.fromisoformat(iso[:10])
        return f"{d.day} {d:%b %Y}"
    except ValueError:
        return iso


def status_badge(status: str) -> QLabel:
    col = STATUS_COLORS.get(status, C.TEXT_SECONDARY)
    b = QLabel(f"●  {status}")
    b.setStyleSheet(f"color:{col}; background:{C.BG_ELEVATED}; border-radius:10px; padding:2px 10px; font-size:11px; font-weight:600;")
    b.setFixedHeight(22)
    b.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
    return b


def project_meta(p: Project) -> str:
    bits = [p.shoot_type, nice_date(p.shoot_date)]
    if p.photo_count:
        bits.append(f"{p.photo_count:,} photos · {human_bytes(p.total_bytes)}")
    else:
        bits.append("No photos yet")
    if p.location:
        bits.append(p.location)
    return " · ".join(bits)


class CoverLabel(QLabel):
    """Cover photo cropped to fill. `stretch=True` follows the card width (dashboard), else fixed size."""

    def __init__(self, w: int, h: int, stretch: bool = False):
        super().__init__()
        self._photo_id: int | None = None
        if stretch:
            self.setFixedHeight(h)
            self.setMinimumWidth(120)
            self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        else:
            self.setFixedSize(w, h)
        self.setAlignment(Qt.AlignCenter)
        self.setStyleSheet(f"background:{C.BG_ELEVATED}; border-radius:6px;")

    def set_photo(self, photo_id: int | None) -> None:
        self._photo_id = photo_id
        self._render()

    def _render(self) -> None:
        px = cover_pixmap(self._photo_id, max(self.width(), 1), self.height())
        self.setPixmap(px if px else pixmap("image", C.TEXT_DISABLED, 22))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self._photo_id:
            self._render()


class ProjectRow(QFrame):
    clicked = Signal(int)

    def __init__(self, p: Project):
        super().__init__()
        self.project = p
        self.setObjectName("ProjectRow")
        self.setCursor(Qt.PointingHandCursor)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 12, 16, 12)
        lay.setSpacing(14)
        self.cover = CoverLabel(96, 64)
        self.cover.set_photo(p.cover_photo_id)
        lay.addWidget(self.cover)
        text = QVBoxLayout()
        text.setSpacing(4)
        text.addWidget(label(p.name, "h14"))
        text.addWidget(label(project_meta(p), "muted"))
        lay.addLayout(text, 1)
        lay.addWidget(status_badge(p.status))

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit(self.project.id)


class ProjectsPage(Page):
    key = "projects"
    open_project = Signal(int)
    new_project = Signal()

    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        new = button("New Project", "primary", "plus")
        new.clicked.connect(self.new_project)
        self.search = QLineEdit()
        self.search.setProperty("role", "field")
        self.search.setPlaceholderText("Filter by client, type or place")
        self.search.setFixedWidth(280)
        self.search.textChanged.connect(self._render)
        self.body.addLayout(hbox(label("Projects", "h24"), None, self.search, new))
        self.count = label("", "muted")
        self.body.addWidget(self.count)
        self.list_host = QWidget()
        self.list_lay = QVBoxLayout(self.list_host)
        self.list_lay.setContentsMargins(0, 0, 0, 0)
        self.list_lay.setSpacing(8)
        self.body.addWidget(self.list_host)
        self.body.addStretch(1)
        self.rows: list[ProjectRow] = []

    def on_show(self) -> None:
        self._render()

    def _clear(self) -> None:
        while self.list_lay.count():
            w = self.list_lay.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.rows = []

    def _render(self) -> None:
        self._clear()
        projects = self.ctx.catalog.projects()
        q = self.search.text().strip().lower()
        shown = [p for p in projects if not q or q in f"{p.name} {p.shoot_type} {p.location} {p.client}".lower()]
        total_photos = sum(p.photo_count for p in projects)
        self.count.setText(f"{len(projects)} projects · {total_photos:,} photos · {self.ctx.settings.projects_dir}")
        if not projects:
            act = button("New Project", "primary", "plus")
            act.clicked.connect(self.new_project)
            self.list_lay.addWidget(EmptyState(
                "folder", "Your shoots will live here",
                "Create a project for each shoot, then import from the memory card.", act))
            return
        if not shown:
            self.list_lay.addWidget(label("No projects match that filter.", "muted"))
            return
        for p in shown:
            row = ProjectRow(p)
            row.clicked.connect(self.open_project)
            self.rows.append(row)
            self.list_lay.addWidget(row)

    def refresh_cover(self, project_id: int) -> None:
        for r in self.rows:
            if r.project.id == project_id and r.project.cover_photo_id:
                r.cover.set_photo(r.project.cover_photo_id)
