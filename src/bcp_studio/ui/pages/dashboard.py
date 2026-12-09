"""Dashboard (Figma page 06). Real numbers from the catalog; projects in progress as cover cards."""
from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QProgressBar, QVBoxLayout, QWidget

from bcp_studio import STAGE
from bcp_studio.core.db import Project
from bcp_studio.ui.context import AppContext
from bcp_studio.ui.pages.base import Page
from bcp_studio.ui.pages.projects import CoverLabel, nice_date, status_badge
from bcp_studio.ui.widgets.common import Card, EmptyState, StatCard, button, hbox, label

BUILD_STAGES = 10
CURRENT_STAGE = 3


def greeting(now: datetime) -> str:
    h = now.hour
    return "Good morning" if h < 12 else "Good afternoon" if h < 17 else "Good evening"


class ProjectCard(QFrame):
    clicked = Signal(int)

    def __init__(self, p: Project):
        super().__init__()
        self.project = p
        self.setObjectName("ProjectCard")
        self.setCursor(Qt.PointingHandCursor)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 12)
        lay.setSpacing(6)
        self.cover = CoverLabel(260, 160, stretch=True)
        self.cover.setStyleSheet(self.cover.styleSheet() + "border-bottom-left-radius:0; border-bottom-right-radius:0;")
        self.cover.set_photo(p.cover_photo_id)
        lay.addWidget(self.cover)
        inner = QVBoxLayout()
        inner.setContentsMargins(14, 4, 14, 0)
        inner.setSpacing(4)
        inner.addLayout(hbox(label(p.name, "h14"), None, status_badge(p.status)))
        inner.addWidget(label(f"{p.shoot_type} · {nice_date(p.shoot_date)} · {p.photo_count:,} photos", "caption"))
        lay.addLayout(inner)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit(self.project.id)


class DashboardPage(Page):
    key = "dashboard"
    open_project = Signal(int)
    new_project = Signal()
    import_photos = Signal()

    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self.settings = ctx.settings

        self.title = label("", "display")
        self.subtitle = label("", "muted")
        col = QVBoxLayout()
        col.setSpacing(4)
        col.addWidget(self.title)
        col.addWidget(self.subtitle)
        head = QHBoxLayout()
        head.addLayout(col, 1)
        self.import_btn = button("Import Photos", "secondary", "download")
        self.new_btn = button("New Project", "primary", "plus")
        self.import_btn.clicked.connect(self.import_photos)
        self.new_btn.clicked.connect(self.new_project)
        head.addWidget(self.import_btn, 0, Qt.AlignTop)
        head.addWidget(self.new_btn, 0, Qt.AlignTop)
        self.body.addLayout(head)

        stats = QGridLayout()
        stats.setSpacing(12)
        self.s_projects = StatCard("Active projects", "0", "")
        self.s_photos = StatCard("Photos in catalog", "0", "")
        self.s_saved = StatCard("AI analysed", "0", "Photos checked for focus, eyes and exposure")
        self.s_client = StatCard("Awaiting client", "0", "Client galleries arrive in Stage 9")
        for i, c in enumerate([self.s_projects, self.s_photos, self.s_saved, self.s_client]):
            stats.addWidget(c, 0, i)
        self.body.addLayout(stats)

        self.view_all = button("View all projects  →", "link")
        self.view_all.clicked.connect(lambda: self.navigate.emit("projects"))
        self.body.addLayout(hbox(label("Projects in progress", "h14"), None, self.view_all))

        self.cards_host = QWidget()
        self.cards = QGridLayout(self.cards_host)
        self.cards.setContentsMargins(0, 0, 0, 0)
        self.cards.setSpacing(12)
        self.body.addWidget(self.cards_host)

        build = Card(spacing=8)
        build.lay.addLayout(hbox(label("Build progress", "h14"), None, label(STAGE, "badge")))
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setRange(0, BUILD_STAGES)
        self.progress.setValue(CURRENT_STAGE)
        build.lay.addWidget(self.progress)
        build.lay.addWidget(label(
            "Next: Stage 4 · Export and Lightroom bridge - JPG presets and XMP sidecars. Then the MVP is ready.",
            "caption", wrap=True))
        self.body.addWidget(build)
        self.body.addStretch(1)
        self.project_cards: list[ProjectCard] = []

    def on_show(self) -> None:
        now = datetime.now()
        name = self.settings.first_name
        projects = self.ctx.catalog.projects()
        st = self.ctx.catalog.stats()
        self.title.setText(f"{greeting(now)}, {name}" if name else greeting(now))
        n = len(projects)
        self.subtitle.setText(f"{now:%A}, {now.day} {now:%B} · " +
                              (f"{n} project{'s' if n != 1 else ''} in progress" if n else "No projects yet"))
        types = {}
        for p in projects:
            types[p.shoot_type] = types.get(p.shoot_type, 0) + 1
        self.s_projects.value.setText(str(n))
        self.s_projects.note.setText(" · ".join(f"{v} {k.lower()}" for k, v in list(types.items())[:3]) or "Create a project to start")
        self.s_photos.value.setText(f"{st['photos']:,}")
        self.s_photos.note.setText(f"{st['pending_thumbs']:,} thumbnails still being made" if st["pending_thumbs"]
                                   else "All thumbnails ready")
        self.s_saved.value.setText(f"{st['analysed']:,}")
        self.import_btn.setEnabled(n > 0)
        self.import_btn.setToolTip("" if n else "Create a project first")
        self._render_cards(projects[:4])

    def _render_cards(self, projects: list[Project]) -> None:
        while self.cards.count():
            w = self.cards.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.project_cards = []
        self.view_all.setVisible(bool(projects))
        if not projects:
            start = button("New Project", "primary", "plus")
            start.clicked.connect(self.new_project)
            self.cards.addWidget(EmptyState(
                "camera", "No projects yet",
                "Each shoot becomes a project: import from the memory card, let the AI cull, then edit and deliver.",
                start), 0, 0, 1, 4)
            return
        for i in range(4):
            self.cards.setColumnStretch(i, 1)
            if i < len(projects):
                c = ProjectCard(projects[i])
                c.clicked.connect(self.open_project)
                self.project_cards.append(c)
                self.cards.addWidget(c, 0, i)
            else:  # keep card widths equal when there are fewer than 4 projects
                spacer = QWidget()
                spacer.setMinimumWidth(1)
                self.cards.addWidget(spacer, 0, i)
