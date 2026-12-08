"""Dashboard (Figma page 06). In Stage 0 it shows the real, empty state; numbers fill in from Stage 1."""
from __future__ import annotations

from datetime import datetime

from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QProgressBar

from bcp_studio import STAGE
from bcp_studio.core.settings import Settings
from bcp_studio.ui.pages.base import Page
from bcp_studio.ui.widgets.common import Card, EmptyState, StatCard, button, hbox, label

BUILD_STAGES = 10  # stages 0..10 -> 10 steps after foundation


def greeting(now: datetime) -> str:
    h = now.hour
    return "Good morning" if h < 12 else "Good afternoon" if h < 17 else "Good evening"


class DashboardPage(Page):
    key = "dashboard"

    def __init__(self, settings: Settings):
        super().__init__()
        self.settings = settings

        self.title = label("", "display")
        self.subtitle = label("", "muted")
        head_text = QHBoxLayout()
        col = Card(role=None, padding=0, spacing=4)
        col.setStyleSheet("background:transparent; border:none;")
        col.lay.addWidget(self.title)
        col.lay.addWidget(self.subtitle)
        head_text.addWidget(col, 1)

        self.import_btn = button("Import Photos", "secondary", "download")
        self.new_btn = button("New Project", "primary", "plus")
        self.import_btn.clicked.connect(lambda: self.toast.emit("Importing photos arrives in Stage 1"))
        self.new_btn.clicked.connect(lambda: self.toast.emit("Creating projects arrives in Stage 1"))
        head_text.addWidget(self.import_btn)
        head_text.addWidget(self.new_btn)
        self.body.addLayout(head_text)

        stats = QGridLayout()
        stats.setSpacing(12)
        self.stat_cards = [
            StatCard("Active projects", "0", "Create a project to start"),
            StatCard("Photos processed", "0", "AI culling arrives in Stage 3"),
            StatCard("Time saved", "0 h", "Measured once culling runs"),
            StatCard("Awaiting client", "0", "Client galleries arrive in Stage 9"),
        ]
        for i, c in enumerate(self.stat_cards):
            stats.addWidget(c, 0, i)
        self.body.addLayout(stats)

        self.body.addWidget(label("Projects in progress", "h14"))
        start = button("New Project", "primary", "plus")
        start.clicked.connect(lambda: self.toast.emit("Creating projects arrives in Stage 1"))
        self.empty = EmptyState(
            "camera",
            "No projects yet",
            "Each shoot becomes a project: import from the memory card, let the AI cull, then edit and deliver.",
            start,
        )
        self.body.addWidget(self.empty)

        build = Card(spacing=8)
        build.lay.addLayout(hbox(label("Build progress", "h14"), None, label(STAGE, "badge")))
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setRange(0, BUILD_STAGES)
        self.progress.setValue(0)
        build.lay.addWidget(self.progress)
        build.lay.addWidget(label(
            "Next: Stage 1 · Projects and import. Then library views (Stage 2) and AI culling (Stage 3), "
            "the MVP target.", "caption", wrap=True))
        self.body.addWidget(build)
        self.body.addStretch(1)

    def on_show(self) -> None:
        now = datetime.now()
        name = self.settings.first_name
        self.title.setText(f"{greeting(now)}, {name}" if name else greeting(now))
        self.subtitle.setText(f"{now:%A}, {now.day} {now:%B} · No projects yet")
