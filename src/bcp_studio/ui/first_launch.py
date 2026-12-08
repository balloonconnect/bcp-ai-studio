"""First-launch welcome (Figma Stage 12 'First launch'): name, studio and projects folder."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QFileDialog, QFormLayout, QLabel, QVBoxLayout

from bcp_studio import APP_NAME
from bcp_studio.core.settings import Settings
from bcp_studio.ui.pages.settings_page import field
from bcp_studio.ui.theme import C
from bcp_studio.ui.widgets.common import button, hbox, label


class FirstLaunchDialog(QDialog):
    def __init__(self, settings: Settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle(f"Welcome to {APP_NAME}")
        self.setModal(True)
        self.setFixedWidth(560)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(32, 32, 32, 28)
        lay.setSpacing(14)

        mark = QLabel("B")
        mark.setObjectName("AppMark")
        mark.setAlignment(Qt.AlignCenter)
        mark.setFixedSize(40, 40)
        mark.setStyleSheet(f"background:{C.ACCENT}; color:{C.TEXT_ON_ACCENT}; border-radius:8px; font-size:20px; font-weight:700;")
        lay.addWidget(mark)
        lay.addWidget(label(f"Welcome to {APP_NAME}", "h24"))
        lay.addWidget(label(
            "Cull, edit and deliver shoots on this PC. Your photos and the AI stay here, "
            "and the app never changes your original files.", "muted", wrap=True))
        lay.addSpacing(6)

        form = QFormLayout()
        form.setSpacing(10)
        self.name = field(settings.photographer_name, "e.g. Vignesh Kannan")
        self.studio = field(settings.studio_name, "Studio name")
        self.projects = field(settings.projects_dir)
        self.projects.setMinimumWidth(300)
        browse = button("Browse", "secondary")
        browse.clicked.connect(self._browse)
        form.addRow(label("Your name", "muted"), self.name)
        form.addRow(label("Studio", "muted"), self.studio)
        form.addRow(label("Projects folder", "muted"), hbox(self.projects, browse))
        lay.addLayout(form)

        self.error = label("", "caption")
        self.error.setStyleSheet(f"color:{C.ERROR};")
        lay.addWidget(self.error)

        self.go = button("Get started", "primary", "check")
        self.go.setDefault(True)
        self.go.clicked.connect(self._accept)
        lay.addLayout(hbox(None, self.go))

    def _browse(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Choose projects folder", self.projects.text() or str(Path.home()))
        if d:
            self.projects.setText(d)

    def _accept(self) -> None:
        if not self.name.text().strip():
            self.error.setText("Please enter your name.")
            self.name.setFocus()
            return
        folder = self.projects.text().strip()
        try:
            Path(folder).mkdir(parents=True, exist_ok=True)
        except OSError as e:
            self.error.setText(f"Can't create that folder: {e.strerror or e}")
            return
        s = self.settings
        s.photographer_name = self.name.text().strip()
        s.studio_name = self.studio.text().strip() or "My studio"
        s.projects_dir = folder
        s.first_run_done = True
        s.save()
        self.accept()
