"""New Project modal (Figma 07 · 28:524) and the Import flow (Figma 08 · 28:1139)."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QDateEdit, QDialog, QFileDialog, QFormLayout, QPlainTextEdit,
    QProgressBar, QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)

from bcp_studio.core.importer import RENAME_OPTIONS, ImportOptions, ImportResult, ScanResult
from bcp_studio.core.media import human_bytes
from bcp_studio.core.projects import SHOOT_TYPES, create_project, project_title, safe_name
from bcp_studio.core.removable import find_cards
from bcp_studio.ui.context import AppContext
from bcp_studio.ui.pages.settings_page import field
from bcp_studio.ui.theme import C
from bcp_studio.ui.widgets.common import Card, button, hbox, label
from bcp_studio.ui.workers import import_job, scan_job


# ------------------------------------------------------------------ new project
class NewProjectDialog(QDialog):
    def __init__(self, ctx: AppContext, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.project_id: int | None = None
        self.setWindowTitle("New project")
        self.setModal(True)
        self.setFixedWidth(560)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(14)
        lay.addWidget(label("New project", "h18"))
        lay.addWidget(label("One project per shoot. Photos are copied into its folder on import.", "muted"))

        form = QFormLayout()
        form.setSpacing(10)
        self.client = field(placeholder="e.g. Vignesh & Priya")
        self.type = QComboBox()
        self.type.addItems(SHOOT_TYPES)
        self.date = QDateEdit(QDate.currentDate())
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("d MMM yyyy")
        self.location = field(placeholder="Optional")
        self.notes = QPlainTextEdit()
        self.notes.setProperty("role", "field")
        self.notes.setPlaceholderText("Optional - package, album size, special requests")
        self.notes.setFixedHeight(64)
        form.addRow(label("Client", "muted"), self.client)
        form.addRow(label("Shoot type", "muted"), self.type)
        form.addRow(label("Shoot date", "muted"), self.date)
        form.addRow(label("Location", "muted"), self.location)
        form.addRow(label("Notes", "muted"), self.notes)
        lay.addLayout(form)

        self.preview = label("", "caption", wrap=True)
        lay.addWidget(self.preview)
        self.error = label("", "caption")
        self.error.setStyleSheet(f"color:{C.ERROR};")
        lay.addWidget(self.error)

        self.import_next = QCheckBox("Import photos next")
        self.import_next.setChecked(True)
        cancel = button("Cancel", "secondary")
        cancel.clicked.connect(self.reject)
        self.create_btn = button("Create project", "primary", "plus")
        self.create_btn.setDefault(True)
        self.create_btn.clicked.connect(self._create)
        lay.addLayout(hbox(self.import_next, None, cancel, self.create_btn))

        for w in (self.client.textChanged, self.type.currentTextChanged, self.date.dateChanged):
            w.connect(self._update_preview)
        self._update_preview()

    def _iso_date(self) -> str:
        return self.date.date().toString("yyyy-MM-dd")

    def _update_preview(self) -> None:
        title = project_title(self.client.text(), self.type.currentText())
        folder = Path(self.ctx.settings.projects_dir) / safe_name(f"{self._iso_date()} {title}")
        self.preview.setText(f"Folder: {folder}")

    def _create(self) -> None:
        if not self.client.text().strip():
            self.error.setText("Enter the client name.")
            self.client.setFocus()
            return
        try:
            self.project_id = create_project(
                self.ctx.catalog, self.ctx.settings.projects_dir, client=self.client.text(),
                shoot_type=self.type.currentText(), shoot_date=self._iso_date(),
                location=self.location.text(), notes=self.notes.toPlainText(),
            )
        except OSError as e:
            self.error.setText(f"Couldn't create the folder: {e.strerror or e}. Check the projects folder in Settings.")
            return
        self.accept()


# ------------------------------------------------------------------ import
class ImportDialog(QDialog):
    """Three steps in one window: choose source and options -> copying -> summary."""

    def __init__(self, ctx: AppContext, project_id: int, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.project = ctx.catalog.project(project_id)
        self.scan_result: ScanResult | None = None
        self.result: ImportResult | None = None
        self._jobs: list = []
        self.setWindowTitle("Import photos")
        self.setModal(True)
        self.setMinimumWidth(640)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 24, 28, 24)
        outer.setSpacing(12)
        outer.addWidget(label("Import photos", "h18"))
        outer.addWidget(label(f"Into {self.project.name}", "muted"))
        self.pages = QStackedWidget()
        outer.addWidget(self.pages)
        self.pages.addWidget(self._setup_page())
        self.pages.addWidget(self._progress_page())
        self.pages.addWidget(self._done_page())

    # ---- step 1
    def _setup_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(12)
        lay.addWidget(label("Source", "h14"))
        self.sources = QButtonGroup(self)
        self.sources.setExclusive(True)
        for card in find_cards():
            b = self._source_button(f"{card.label}", "Memory card · DCIM folder", str(card.dcim))
            lay.addWidget(b)
        self.folder_btn = self._source_button("Choose a folder…", "Any folder on this PC or an external drive", "")
        self.folder_btn.clicked.connect(self._pick_folder)
        lay.addWidget(self.folder_btn)

        self.summary = Card(spacing=4)
        self.summary_title = label("Pick a source to see what will be imported", "h14")
        self.summary_line = label("", "muted", wrap=True)
        self.scan_bar = QProgressBar()
        self.scan_bar.setTextVisible(False)
        self.scan_bar.hide()
        self.summary.lay.addWidget(self.summary_title)
        self.summary.lay.addWidget(self.summary_line)
        self.summary.lay.addWidget(self.scan_bar)
        lay.addWidget(self.summary)

        lay.addWidget(label("Options", "h14"))
        form = QFormLayout()
        form.setSpacing(10)
        self.rename = QComboBox()
        for k, v in RENAME_OPTIONS.items():
            self.rename.addItem(v, k)
        self.backup_on = QCheckBox("Also copy to backup folder")
        self.backup_dir = field(self.ctx.settings.backup_dir, "Choose a second drive")
        bb = button("Browse", "secondary")
        bb.clicked.connect(self._pick_backup)
        self.backup_on.setChecked(bool(self.ctx.settings.backup_dir))
        form.addRow(label("File names", "muted"), self.rename)
        form.addRow(label("Backup", "muted"), self.backup_on)
        form.addRow(label("", "muted"), hbox(self.backup_dir, bb))
        lay.addLayout(form)
        lay.addWidget(label("The memory card is only read - nothing on it is changed or deleted.", "caption"))

        cancel = button("Cancel", "secondary")
        cancel.clicked.connect(self.reject)
        self.go_btn = button("Import", "primary", "download")
        self.go_btn.setEnabled(False)
        self.go_btn.clicked.connect(self._start_import)
        lay.addLayout(hbox(None, cancel, self.go_btn))
        return w

    def _source_button(self, title: str, sub: str, path: str) -> QPushButton:
        b = QPushButton(f"{title}\n{sub}")
        b.setObjectName("SourceOption")
        b.setCheckable(True)
        b.setCursor(Qt.PointingHandCursor)
        b.setProperty("source", path)
        self.sources.addButton(b)
        if path:
            b.clicked.connect(lambda: self._scan(path))
        return b

    def _pick_folder(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Choose the folder with photos", str(Path.home()))
        if d:
            self.folder_btn.setText(f"{d}\nFolder")
            self._scan(d)
        elif not self.scan_result:
            self.folder_btn.setChecked(False)

    def _pick_backup(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Choose backup folder", self.backup_dir.text() or str(Path.home()))
        if d:
            self.backup_dir.setText(d)
            self.backup_on.setChecked(True)

    def _scan(self, path: str) -> None:
        self.go_btn.setEnabled(False)
        self.summary_title.setText("Checking photos…")
        self.summary_line.setText(path)
        self.scan_bar.show()
        self.scan_bar.setRange(0, 0)
        th, job = scan_job(self, path, self.project.id, self.ctx.db_path)
        self._jobs.append((th, job))
        job.progress.connect(lambda d, t, n: (self.scan_bar.setRange(0, t), self.scan_bar.setValue(d)))
        job.done.connect(self._scanned)
        job.failed.connect(lambda e: self.summary_title.setText(f"Couldn't read that folder: {e}"))

    def _scanned(self, res: ScanResult) -> None:
        self.scan_result = res
        self.scan_bar.hide()
        n = len(res.new_files)
        if not res.files:
            self.summary_title.setText("No photos found here")
            self.summary_line.setText("Supported: JPG, RAW (NEF, CR2, CR3, ARW, RAF, DNG…), PNG, TIFF, HEIC.")
            return
        raws = sum(f.raw for f in res.new_files)
        size = sum(f.size for f in res.new_files)
        self.summary_title.setText(f"{n:,} new photos · {human_bytes(size)}")
        bits = [f"{raws:,} RAW · {n - raws:,} JPG/other"]
        if res.duplicate_count:
            bits.append(f"{res.duplicate_count:,} already in this project will be skipped")
        if res.unreadable:
            bits.append(f"{len(res.unreadable)} couldn't be read")
        self.summary_line.setText(" · ".join(bits))
        self.go_btn.setEnabled(n > 0)
        self.go_btn.setText(f"Import {n:,} photos")

    # ---- step 2
    def _progress_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(10)
        self.copy_title = label("Copying photos…", "h14")
        self.copy_bar = QProgressBar()
        self.copy_bar.setTextVisible(False)
        self.copy_line = label("", "muted")
        lay.addWidget(self.copy_title)
        lay.addWidget(self.copy_bar)
        lay.addWidget(self.copy_line)
        lay.addWidget(label("You can keep working; thumbnails are made in the background.", "caption"))
        self.stop_btn = button("Stop import", "secondary")
        lay.addLayout(hbox(None, self.stop_btn))
        lay.addStretch(1)
        return w

    def _start_import(self) -> None:
        backup = self.backup_dir.text().strip() if self.backup_on.isChecked() else ""
        if backup and Path(backup).resolve() == Path(self.project.folder).resolve().parent:
            self.summary_line.setText("Choose a backup folder on a different drive from your projects.")
            return
        if backup and backup != self.ctx.settings.backup_dir:
            self.ctx.settings.backup_dir = backup
            self.ctx.settings.save()
        opts = ImportOptions(rename=self.rename.currentData(), backup_dir=backup)
        self.pages.setCurrentIndex(1)
        th, job = import_job(self, self.project.id, self.scan_result, opts, self.ctx.db_path)
        self._jobs.append((th, job))
        total = len(self.scan_result.new_files)
        self.copy_bar.setRange(0, max(total, 1))
        job.progress.connect(lambda d, t, n: (self.copy_bar.setValue(d),
                                              self.copy_line.setText(f"{d:,} of {t:,}" + (f" · {n}" if n else ""))))
        job.done.connect(self._imported)
        job.failed.connect(lambda e: (self.copy_title.setText("Import stopped"), self.copy_line.setText(e)))
        self.stop_btn.clicked.connect(lambda: (job.cancel.set(), self.stop_btn.setEnabled(False),
                                               self.copy_title.setText("Stopping after this photo…")))

    # ---- step 3
    def _done_page(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(10)
        self.done_title = label("", "h14")
        self.done_line = label("", "muted", wrap=True)
        self.done_errors = label("", "caption", wrap=True)
        self.done_errors.setStyleSheet(f"color:{C.WARNING};")
        lay.addWidget(self.done_title)
        lay.addWidget(self.done_line)
        lay.addWidget(self.done_errors)
        close = button("View photos", "primary", "image")
        close.clicked.connect(self.accept)
        lay.addLayout(hbox(None, close))
        lay.addStretch(1)
        return w

    def _imported(self, res: ImportResult) -> None:
        self.result = res
        self.ctx.thumbs.wake()
        self.pages.setCurrentIndex(2)
        self.done_title.setText(("Import stopped · " if res.cancelled else "Import complete · ") +
                                f"{res.copied:,} photos copied")
        parts = []
        if res.backed_up:
            parts.append(f"{res.backed_up:,} backed up")
        if res.skipped:
            parts.append(f"{res.skipped:,} skipped as duplicates")
        if res.failed:
            parts.append(f"{res.failed:,} failed")
        self.done_line.setText(" · ".join(parts) or "Everything copied and verified.")
        if res.errors:
            self.done_errors.setText("\n".join(res.errors[:6]) + (f"\n…and {len(res.errors) - 6} more in the log"
                                                                  if len(res.errors) > 6 else ""))

    def reject(self) -> None:
        for th, job in self._jobs:  # stop any running scan/import before closing
            if th.isRunning():
                job.cancel.set()
                th.quit()
                th.wait(5000)
        super().reject()
