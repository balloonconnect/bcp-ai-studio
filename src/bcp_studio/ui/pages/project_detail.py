"""One project: header, import button and a thumbnail grid that fills in as thumbnails are made.
(The full library - loupe, compare, ratings - arrives in Stage 2.)"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon, QPixmap, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import QListView

from bcp_studio.core.db import THUMB_DONE, THUMB_FAILED
from bcp_studio.core.media import format_exposure, human_bytes
from bcp_studio.core.thumbs import thumb_path
from bcp_studio.ui.context import AppContext
from bcp_studio.ui.icons import pixmap
from bcp_studio.ui.pages.base import Page
from bcp_studio.ui.pages.projects import nice_date, status_badge
from bcp_studio.ui.theme import C
from bcp_studio.ui.widgets.common import EmptyState, button, hbox, label

CELL_W, CELL_H = 184, 184  # square cells so portrait and landscape get equal room


def _fit(px: QPixmap) -> QPixmap:
    return px.scaled(CELL_W * 2, CELL_H * 2, Qt.KeepAspectRatio, Qt.SmoothTransformation)


class ProjectPage(Page):
    key = "project"
    import_requested = Signal(int)
    back = Signal()

    def __init__(self, ctx: AppContext):
        super().__init__()
        self.ctx = ctx
        self.project_id: int | None = None
        self.items: dict[int, QStandardItem] = {}
        self.pending: set[int] = set()

        back = button("Projects", "link", "chevron_down")
        back.setIcon(QIcon())
        back.setText("‹  Projects")
        back.clicked.connect(self.back)
        self.body.addLayout(hbox(back, None))

        self.title = label("", "h24")
        self.status_slot = hbox()
        self.import_btn = button("Import Photos", "primary", "download")
        self.import_btn.clicked.connect(lambda: self.import_requested.emit(self.project_id))
        self.folder_btn = button("Open folder", "secondary", "folder")
        self.folder_btn.clicked.connect(self._open_folder)
        head = hbox(self.title, 8)
        head.addLayout(self.status_slot)
        self.status_slot.setAlignment(Qt.AlignVCenter)
        head.addStretch(1)
        head.addWidget(self.folder_btn)
        head.addWidget(self.import_btn)
        self.body.addLayout(head)
        self.meta = label("", "muted")
        self.thumb_note = label("", "caption")
        self.body.addLayout(hbox(self.meta, None, self.thumb_note))

        self.empty = EmptyState("download", "No photos in this project yet",
                                "Import from a memory card or a folder. The card is only read, never changed.",
                                None)
        self.body.addWidget(self.empty)

        self.model = QStandardItemModel(self)
        self.grid = QListView()
        self.grid.setObjectName("PhotoGrid")
        self.grid.setViewMode(QListView.IconMode)
        self.grid.setResizeMode(QListView.Adjust)
        self.grid.setMovement(QListView.Static)
        self.grid.setUniformItemSizes(True)
        self.grid.setIconSize(QSize(CELL_W, CELL_H))
        self.grid.setGridSize(QSize(CELL_W + 16, CELL_H + 34))
        self.grid.setSpacing(4)
        self.grid.setSelectionMode(QListView.ExtendedSelection)
        self.grid.setModel(self.model)
        self.grid.setMinimumHeight(420)
        self.body.addWidget(self.grid, 1)

        self._placeholder = QIcon(pixmap("image", C.TEXT_DISABLED, 28))
        self._failed = QIcon(pixmap("image", C.ERROR, 28))

    def show_project(self, project_id: int) -> None:
        self.project_id = project_id
        self.on_show()

    def on_show(self) -> None:
        if self.project_id is None:
            return
        p = self.ctx.catalog.project(self.project_id)
        if p is None:
            self.back.emit()
            return
        self.title.setText(p.name)
        while self.status_slot.count():
            w = self.status_slot.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.status_slot.addWidget(status_badge(p.status))
        bits = [p.shoot_type, nice_date(p.shoot_date)]
        if p.location:
            bits.append(p.location)
        bits.append(f"{p.photo_count:,} photos" + (f" ({p.raw_count:,} RAW)" if p.raw_count else ""))
        if p.total_bytes:
            bits.append(human_bytes(p.total_bytes))
        self.meta.setText(" · ".join(bits))
        self._load_photos()

    def _load_photos(self) -> None:
        photos = self.ctx.catalog.photos(self.project_id)
        self.model.clear()
        self.items.clear()
        self.pending.clear()
        self.empty.setVisible(not photos)
        self.grid.setVisible(bool(photos))
        for ph in photos:
            it = QStandardItem(ph.original_name)
            it.setEditable(False)
            it.setData(ph.id, Qt.UserRole)
            tip = [ph.original_name]
            if ph.capture_time:
                tip.append(ph.capture_time.replace("T", "  "))
            if ph.camera:
                tip.append(ph.camera + (f" · {ph.lens}" if ph.lens else ""))
            if exp := format_exposure(ph):
                tip.append(exp)
            it.setToolTip("\n".join(tip))
            if ph.thumb_status == THUMB_DONE and thumb_path(ph.id).exists():
                it.setIcon(QIcon(_fit(QPixmap(str(thumb_path(ph.id))))))
            elif ph.thumb_status == THUMB_FAILED:
                it.setIcon(self._failed)
            else:
                it.setIcon(self._placeholder)
                self.pending.add(ph.id)
            self.items[ph.id] = it
            self.model.appendRow(it)
        self._set_pending(len(self.pending))

    def _set_pending(self, n: int) -> None:
        self.thumb_note.setText(f"Making thumbnails · {n:,} left" if n else "")

    def on_thumb_ready(self, photo_id: int, project_id: int) -> None:
        if project_id != self.project_id:
            return
        it = self.items.get(photo_id)
        if not it:
            return
        p = thumb_path(photo_id)
        if p.exists():
            it.setIcon(QIcon(_fit(QPixmap(str(p)))))
        else:
            it.setIcon(self._failed)
        self.pending.discard(photo_id)
        self._set_pending(len(self.pending))

    def _open_folder(self) -> None:
        p = self.ctx.catalog.project(self.project_id)
        if p and Path(p.folder).exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(p.folder))
