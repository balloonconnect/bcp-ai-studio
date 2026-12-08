"""Settings (Figma page 16) - Stage 0 covers General, Storage and About."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog, QFormLayout, QLineEdit

from bcp_studio import APP_NAME, STAGE, __version__
from bcp_studio.core import paths
from bcp_studio.core.settings import Settings
from bcp_studio.ui.pages.base import Page
from bcp_studio.ui.widgets.common import Card, button, hbox, label


def field(text: str = "", placeholder: str = "") -> QLineEdit:
    f = QLineEdit(text)
    f.setProperty("role", "field")
    f.setPlaceholderText(placeholder)
    f.setMinimumWidth(360)
    return f


class SettingsPage(Page):
    key = "settings"
    saved = Signal()

    def __init__(self, settings: Settings):
        super().__init__()
        self.settings = settings
        self.body.addWidget(label("Settings", "h24"))

        # General
        gen = Card(spacing=12)
        gen.lay.addWidget(label("General", "h14"))
        form = QFormLayout()
        form.setSpacing(10)
        self.name = field(placeholder="e.g. Vignesh Kannan")
        self.studio = field(placeholder="Studio name")
        form.addRow(label("Your name", "muted"), self.name)
        form.addRow(label("Studio", "muted"), self.studio)
        gen.lay.addLayout(form)
        self.body.addWidget(gen)

        # Storage
        st = Card(spacing=12)
        st.lay.addWidget(label("Storage", "h14"))
        st.lay.addWidget(label("Originals are copied here on import and never changed by the app.", "caption"))
        form2 = QFormLayout()
        form2.setSpacing(10)
        self.projects = field()
        self.backup = field(placeholder="Optional second drive for a backup copy on import")
        b1 = button("Browse", "secondary")
        b1.clicked.connect(lambda: self._browse(self.projects))
        b2 = button("Browse", "secondary")
        b2.clicked.connect(lambda: self._browse(self.backup))
        form2.addRow(label("Projects folder", "muted"), hbox(self.projects, b1))
        form2.addRow(label("Backup folder", "muted"), hbox(self.backup, b2))
        st.lay.addLayout(form2)
        self.body.addWidget(st)

        # About
        ab = Card(spacing=8)
        ab.lay.addWidget(label("About", "h14"))
        ab.lay.addWidget(label(f"{APP_NAME} {__version__} · {STAGE}", "muted"))
        ab.lay.addWidget(label(f"App data: {paths.data_dir()}", "caption"))
        logs = button("Open log folder", "secondary")
        logs.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(paths.logs_dir()))))
        ab.lay.addLayout(hbox(logs, None))
        self.body.addWidget(ab)

        self.save_btn = button("Save changes", "primary", "check")
        self.save_btn.clicked.connect(self.save)
        self.body.addLayout(hbox(None, self.save_btn))
        self.body.addStretch(1)

    def _browse(self, target: QLineEdit) -> None:
        d = QFileDialog.getExistingDirectory(self, "Choose folder", target.text() or str(Path.home()))
        if d:
            target.setText(d)

    def on_show(self) -> None:
        s = self.settings
        self.name.setText(s.photographer_name)
        self.studio.setText(s.studio_name)
        self.projects.setText(s.projects_dir)
        self.backup.setText(s.backup_dir)

    def save(self) -> None:
        projects = self.projects.text().strip()
        if not projects:
            self.toast.emit("Choose a projects folder first")
            return
        try:
            Path(projects).mkdir(parents=True, exist_ok=True)
        except OSError as e:
            self.toast.emit(f"Can't use that folder: {e.strerror or e}")
            return
        s = self.settings
        s.photographer_name = self.name.text().strip()
        s.studio_name = self.studio.text().strip() or "My studio"
        s.projects_dir = projects
        s.backup_dir = self.backup.text().strip()
        s.save()
        self.saved.emit()
        self.toast.emit("Settings saved")
