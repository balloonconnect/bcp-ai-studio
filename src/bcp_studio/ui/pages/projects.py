"""Projects (Figma page 07). Stage 0 shows the empty state; Stage 1 adds the list and the New Project modal."""
from __future__ import annotations

from bcp_studio.core.settings import Settings
from bcp_studio.ui.pages.base import Page
from bcp_studio.ui.widgets.common import EmptyState, button, hbox, label


class ProjectsPage(Page):
    key = "projects"

    def __init__(self, settings: Settings):
        super().__init__()
        self.settings = settings
        new = button("New Project", "primary", "plus")
        new.clicked.connect(lambda: self.toast.emit("Creating projects arrives in Stage 1"))
        self.body.addLayout(hbox(label("Projects", "h24"), None, new))
        self.folder = label("", "muted")
        self.body.addWidget(self.folder)
        act = button("Open Settings", "secondary", "settings")
        act.clicked.connect(lambda: self.navigate.emit("settings"))
        self.body.addWidget(EmptyState(
            "folder",
            "Your shoots will live here",
            "Projects are saved in your projects folder. You can change the folder in Settings.",
            act,
        ))
        self.body.addStretch(1)

    def on_show(self) -> None:
        self.folder.setText(f"Projects folder: {self.settings.projects_dir}")
