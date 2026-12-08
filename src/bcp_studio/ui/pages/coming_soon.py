"""Placeholder for screens built in later stages - says what is coming and when."""
from __future__ import annotations

from bcp_studio.ui.navigation import NavEntry
from bcp_studio.ui.pages.base import Page
from bcp_studio.ui.widgets.common import EmptyState, button, hbox, label


class ComingSoonPage(Page):
    def __init__(self, entry: NavEntry):
        super().__init__()
        self.key = entry.key
        self.body.addLayout(hbox(label(entry.title, "h24"), None, label(f"Stage {entry.stage}", "badge")))
        back = button("Back to Dashboard", "secondary", "home")
        back.clicked.connect(lambda: self.navigate.emit("dashboard"))
        self.body.addWidget(EmptyState(entry.icon, f"Arrives in Stage {entry.stage}", entry.summary, back))
        self.body.addStretch(1)
