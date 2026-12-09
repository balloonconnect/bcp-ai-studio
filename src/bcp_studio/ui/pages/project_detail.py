"""Library for one project (Figma page 08): grid, loupe, compare and fullscreen, with filters, an info panel
and keyboard culling. All views share one photo list and one selection.

Keys  G grid · E/Enter loupe · C compare · F fullscreen · Esc back · I info · Z zoom
      P pick · X reject · U unflag · 0–5 stars · 6–9 red/yellow/green/blue · ←/→ previous/next
      Ctrl+Z undo · Ctrl+Shift+Z redo
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QItemSelectionModel, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QButtonGroup, QComboBox, QHBoxLayout, QLineEdit, QListView, QPushButton, QSlider,
    QStackedWidget, QVBoxLayout, QWidget,
)

from bcp_studio.core.media import human_bytes
from bcp_studio.ui.context import AppContext
from bcp_studio.ui.library.delegate import THUMBS, PhotoDelegate
from bcp_studio.ui.library.fullscreen import FullscreenView
from bcp_studio.ui.library.image_view import ImageView, PreviewLoader
from bcp_studio.ui.library.info_panel import InfoPanel
from bcp_studio.ui.library.model import FLAG_PICK, FLAG_REJECT, LABELS, Filter, PhotoModel
from bcp_studio.ui.pages.base import Page
from bcp_studio.ui.pages.projects import nice_date, status_badge
from bcp_studio.ui.theme import C
from bcp_studio.ui.widgets.common import EmptyState, button, hbox, label

GRID, LOUPE, COMPARE = "grid", "loupe", "compare"


def _seg(text: str, tip: str) -> QPushButton:
    b = QPushButton(text)
    b.setCheckable(True)
    b.setToolTip(tip)
    b.setCursor(Qt.PointingHandCursor)
    b.setFixedHeight(28)
    b.setStyleSheet(
        f"QPushButton {{ background:transparent; border:none; border-radius:5px; padding:0 12px; color:{C.TEXT_SECONDARY}; }}"
        f"QPushButton:hover {{ color:{C.TEXT}; }}"
        f"QPushButton:checked {{ background:{C.BG_ELEVATED}; color:{C.TEXT}; font-weight:600; }}")
    return b


def _combo(items: list[tuple[str, object]], tip: str, width: int = 110) -> QComboBox:
    c = QComboBox()
    c.setFixedWidth(width)          # fixed so the toolbar fits a 1366 px laptop screen
    c.view().setMinimumWidth(170)   # the open list can be wider than the closed box
    c.setStyleSheet("QComboBox { padding: 5px 8px; }")
    for text, data in items:
        c.addItem(text, data)
    c.setToolTip(tip)
    return c


class ProjectPage(Page):
    key = "project"
    import_requested = Signal(int)
    cull_requested = Signal(int)
    back = Signal()

    def __init__(self, ctx: AppContext):
        super().__init__(scroll=False)
        self.ctx = ctx
        self.project_id: int | None = None
        self.mode = GRID
        self.auto_advance = True
        self.fullscreen: FullscreenView | None = None
        self._compare_a_row = self._compare_b_row = 0
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(0)

        self.model = PhotoModel(ctx.catalog, self)
        self.loader = PreviewLoader(self)

        # ---- header ---------------------------------------------------
        head_box = QWidget()
        head = QVBoxLayout(head_box)
        head.setContentsMargins(24, 14, 24, 10)
        head.setSpacing(6)
        back = button("‹  Projects", "link")
        back.clicked.connect(self.back)
        head.addLayout(hbox(back, None))
        self.title = label("", "h24")
        self.status_slot = QHBoxLayout()
        self.import_btn = button("Import Photos", "primary", "download")
        self.import_btn.clicked.connect(lambda: self.import_requested.emit(self.project_id))
        self.folder_btn = button("Open folder", "secondary", "folder")
        self.folder_btn.clicked.connect(self._open_folder)
        row = hbox(self.title, 8)
        row.addLayout(self.status_slot)
        row.addStretch(1)
        row.addWidget(self.folder_btn)
        self.cull_btn = button("AI Cull", "secondary", "sparkles")
        self.cull_btn.clicked.connect(lambda: self.cull_requested.emit(self.project_id))
        row.addWidget(self.cull_btn)
        row.addWidget(self.import_btn)
        head.addLayout(row)
        self.meta = label("", "muted")
        self.thumb_note = label("", "caption")
        self.count = label("", "caption")
        head.addLayout(hbox(self.meta, None, self.thumb_note, 12, self.count))
        self.body.addWidget(head_box)

        # ---- toolbar --------------------------------------------------
        bar = QWidget()
        bar.setObjectName("LibBar")
        bar.setStyleSheet(f"QWidget#LibBar {{ background:{C.BG_SECONDARY}; border-top:1px solid {C.BORDER};"
                          f" border-bottom:1px solid {C.BORDER}; }}")
        tb = QHBoxLayout(bar)
        tb.setContentsMargins(16, 6, 16, 6)
        tb.setSpacing(8)
        seg_box = QWidget()
        seg_box.setObjectName("Seg")
        seg_box.setStyleSheet(f"QWidget#Seg {{ background:{C.BG_PANEL}; border:1px solid {C.BORDER}; border-radius:7px; }}")
        seg = QHBoxLayout(seg_box)
        seg.setContentsMargins(2, 2, 2, 2)
        seg.setSpacing(2)
        self.view_btns = QButtonGroup(self)
        for key, text, tip in ((GRID, "Grid", "Grid · G"), (LOUPE, "Loupe", "Loupe · E"), (COMPARE, "Compare", "Compare · C")):
            b = _seg(text, tip)
            b.setProperty("mode", key)
            b.clicked.connect(lambda _=False, k=key: self.set_mode(k))
            self.view_btns.addButton(b)
            seg.addWidget(b)
        tb.addWidget(seg_box)
        self.full_btn = _seg("⛶", "Fullscreen · F")
        self.full_btn.setCheckable(False)
        self.full_btn.setFixedWidth(34)
        self.full_btn.clicked.connect(self.open_fullscreen)
        tb.addWidget(self.full_btn)
        tb.addSpacing(6)

        self.flag_filter = _combo([("All photos", "all"), ("Picks", "picks"), ("Rejected", "rejected"),
                                   ("Unflagged", "unflagged"), ("Hide rejected", "not_rejected")], "Flag filter", 120)
        self.rating_filter = _combo([("Any rating", 0)] + [(f"{'★' * n} and up", n) for n in range(1, 6)], "Minimum rating", 108)
        self.label_filter = _combo([("Any label", "")] + [(n.title(), n) for n in LABELS], "Colour label", 98)
        self.kind_filter = _combo([("RAW + JPG", "all"), ("RAW only", "raw"), ("JPG only", "jpg")], "File type", 120)
        self.sort = _combo([("Capture time", "time"), ("File name", "name"), ("Rating", "rating")], "Sort", 132)
        self.search = QLineEdit()
        self.search.setProperty("role", "field")
        self.search.setPlaceholderText("Find file, camera, lens")
        self.search.setMinimumWidth(110)
        self.search.setMaximumWidth(200)
        self.search.setClearButtonEnabled(True)
        for w in (self.flag_filter, self.rating_filter, self.label_filter, self.kind_filter, self.sort):
            w.currentIndexChanged.connect(self._filter_changed)
            tb.addWidget(w)
        self.search.textChanged.connect(self._filter_changed)
        tb.addWidget(self.search)
        tb.addStretch(1)
        self.size_slider = QSlider(Qt.Horizontal)
        self.size_slider.setRange(110, 340)
        self.size_slider.setValue(200)
        self.size_slider.setFixedWidth(84)
        self.size_slider.setToolTip("Thumbnail size")
        self.size_slider.valueChanged.connect(self._set_cell)
        tb.addWidget(self.size_slider)
        self.info_btn = _seg("Info", "Info panel · I")
        self.info_btn.setChecked(True)
        self.info_btn.clicked.connect(lambda: self.toggle_info(self.info_btn.isChecked()))
        tb.addWidget(self.info_btn)
        self.body.addWidget(bar)

        # ---- content --------------------------------------------------
        content = QHBoxLayout()
        content.setContentsMargins(0, 0, 0, 0)
        content.setSpacing(0)
        self.stack = QStackedWidget()

        self.empty = EmptyState("download", "No photos in this project yet",
                                "Import from a memory card or a folder. The card is only read, never changed.", None)
        empty_wrap = QWidget()
        ew = QVBoxLayout(empty_wrap)
        ew.setContentsMargins(24, 24, 24, 24)
        ew.addWidget(self.empty)
        ew.addStretch(1)

        self.grid = QListView()
        self.grid.setObjectName("PhotoGrid")
        self.grid.setViewMode(QListView.IconMode)
        self.grid.setResizeMode(QListView.Adjust)
        self.grid.setMovement(QListView.Static)
        self.grid.setUniformItemSizes(True)
        self.grid.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.grid.setMouseTracking(True)
        self.grid.setModel(self.model)
        self.grid_delegate = PhotoDelegate(QSize(212, 184))
        self.grid.setItemDelegate(self.grid_delegate)
        self.grid.doubleClicked.connect(lambda _: self.set_mode(LOUPE))
        self.grid.setStyleSheet(f"QListView {{ background:{C.BG_PRIMARY}; border:none; padding:8px; }}")
        self.selection = self.grid.selectionModel()
        self._set_cell(200)

        self.loupe = ImageView(self.loader)
        self.compare_a = ImageView(self.loader)
        self.compare_b = ImageView(self.loader)
        self.compare_a.view_changed.connect(self.compare_b.set_view)
        self.compare_b.view_changed.connect(self.compare_a.set_view)

        compare_page = QWidget()
        cv = QHBoxLayout(compare_page)
        cv.setContentsMargins(0, 0, 0, 0)
        cv.setSpacing(2)
        cv.addWidget(self.compare_a, 1)
        cv.addWidget(self.compare_b, 1)

        self.filmstrip = QListView()
        self.filmstrip.setFlow(QListView.LeftToRight)
        self.filmstrip.setWrapping(False)
        self.filmstrip.setUniformItemSizes(True)
        self.filmstrip.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.filmstrip.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.filmstrip.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.filmstrip.setMouseTracking(True)
        self.filmstrip.setModel(self.model)
        self.filmstrip.setSelectionModel(self.selection)
        self.filmstrip.setItemDelegate(PhotoDelegate(QSize(124, 104), show_name=False))
        self.filmstrip.setFixedHeight(118)
        self.filmstrip.setStyleSheet(f"QListView {{ background:{C.BG_SECONDARY}; border:none; border-top:1px solid {C.BORDER}; }}")

        self.view_area = QStackedWidget()
        self.view_area.addWidget(self.loupe)
        self.view_area.addWidget(compare_page)
        viewer = QWidget()
        vv = QVBoxLayout(viewer)
        vv.setContentsMargins(0, 0, 0, 0)
        vv.setSpacing(0)
        vv.addWidget(self.view_area, 1)
        vv.addWidget(self.filmstrip)

        self.stack.addWidget(empty_wrap)   # 0
        self.stack.addWidget(self.grid)    # 1
        self.stack.addWidget(viewer)       # 2
        content.addWidget(self.stack, 1)
        self.info = InfoPanel()
        self.info.mark.connect(lambda f, v: self.mark(f, v))
        content.addWidget(self.info)
        self.body.addLayout(content, 1)

        self.selection.currentChanged.connect(lambda *_: self._current_changed())
        self.selection.selectionChanged.connect(lambda *_: self._selection_changed())
        self.model.marks_changed.connect(self._marks_changed)
        self._bind_keys(self, Qt.WidgetWithChildrenShortcut)
        self._sync_mode_buttons()

    # ================================================================ keys
    def _bind_keys(self, host: QWidget, context) -> None:
        def k(seq, fn):
            QShortcut(QKeySequence(seq), host, activated=fn, context=context)

        k("G", lambda: self.set_mode(GRID))
        k("E", lambda: self.set_mode(LOUPE))
        k("Return", lambda: self.set_mode(LOUPE))
        k("C", lambda: self.set_mode(COMPARE))
        k("F", self.toggle_fullscreen)
        k("Escape", self._escape)
        k("I", lambda: self.toggle_info(not self.info.isVisible()))
        k("Z", self.toggle_zoom)
        k("Right", lambda: self.step(1))
        k("Left", lambda: self.step(-1))
        k("P", lambda: self.mark("flag", FLAG_PICK, advance=True))
        k("X", lambda: self.mark("flag", FLAG_REJECT, advance=True))
        k("U", lambda: self.mark("flag", 0))
        for n in range(6):
            k(str(n), lambda n=n: self.mark("rating", n, advance=n > 0))
        for key, name in zip("6789", LABELS):
            k(key, lambda name=name: self.mark("color_label", name, toggle=True))
        k("Ctrl+Z", self.undo)
        k("Ctrl+Shift+Z", self.redo)
        k("Ctrl+Y", self.redo)

    # ================================================================ loading
    def show_project(self, project_id: int) -> None:
        if project_id != self.project_id:
            self.project_id = project_id
            for w in (self.flag_filter, self.rating_filter, self.label_filter, self.kind_filter, self.sort, self.search):
                w.blockSignals(True)
            for c in (self.flag_filter, self.rating_filter, self.label_filter, self.kind_filter, self.sort):
                c.setCurrentIndex(0)
            self.search.clear()
            for w in (self.flag_filter, self.rating_filter, self.label_filter, self.kind_filter, self.sort, self.search):
                w.blockSignals(False)
            self.model.filter = Filter()
            self.model.load(project_id)
            self.set_mode(GRID)
            if self.model.rowCount():
                self.select_row(0)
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
        if p.photo_count != len(self.model.all):  # a new import arrived
            cur = self.current_photo()
            self.model.load(self.project_id)
            if cur:
                self.select_photo(cur.id)
            elif self.model.rowCount():
                self.select_row(0)
        self._update_pending()
        self._refresh_stack()
        self._update_count()
        self._update_info()

    def _refresh_stack(self) -> None:
        if not self.model.all:
            self.stack.setCurrentIndex(0)
        else:
            self.stack.setCurrentIndex(1 if self.mode == GRID else 2)

    def _update_pending(self) -> None:
        n = sum(1 for p in self.model.all if p.thumb_status == 0)
        self.thumb_note.setText(f"Making thumbnails · {n:,} left" if n else "")

    def on_thumb_ready(self, photo_id: int, project_id: int) -> None:
        if project_id != self.project_id:
            return
        THUMBS.drop(photo_id)
        p = self.model.by_id.get(photo_id)
        if p:
            p.thumb_status = 1
        self.model.refresh_photo(photo_id)
        self._update_pending()
        cur = self.current_photo()
        if cur and cur.id == photo_id and self.mode == LOUPE:
            self._show_current()

    # ================================================================ selection
    def current_photo(self):
        ix = self.selection.currentIndex()
        return self.model.photo_at(ix.row()) if ix.isValid() else None

    def selected_ids(self) -> list[int]:
        rows = sorted(i.row() for i in self.selection.selectedIndexes())
        ids = [self.model.rows[r].id for r in rows if r < len(self.model.rows)]
        if not ids and (cur := self.current_photo()):
            ids = [cur.id]
        return ids

    def select_row(self, row: int, extend: bool = False) -> None:
        if not (0 <= row < self.model.rowCount()):
            return
        ix = self.model.index(row)
        flags = QItemSelectionModel.Current
        flags |= QItemSelectionModel.Select if extend else QItemSelectionModel.ClearAndSelect
        self.selection.setCurrentIndex(ix, flags)
        self.grid.scrollTo(ix)
        self.filmstrip.scrollTo(ix, QAbstractItemView.PositionAtCenter)

    def select_photo(self, photo_id: int) -> None:
        r = self.model.row_of(photo_id)
        if r >= 0:
            self.select_row(r)

    def step(self, d: int) -> None:
        if self.mode == COMPARE and not self.fullscreen:
            # arrows move the candidate (right side); the left photo stays as the reference
            self._compare_b_row = max(0, min(self.model.rowCount() - 1, self._compare_b_row + d))
            self._show_compare()
            return
        ix = self.selection.currentIndex()
        self.select_row((ix.row() if ix.isValid() else -1) + d)

    def _current_changed(self) -> None:
        if self.mode == LOUPE or self.fullscreen:
            self._show_current()
        self._update_info()

    def _selection_changed(self) -> None:
        self._update_info()
        self._update_count()
        if self.mode == COMPARE:
            self._reset_compare()

    def _update_info(self) -> None:
        cur = self.current_photo()
        self.info.show_photo(cur, len(self.selection.selectedIndexes()), self.model.ai.get(cur.id) if cur else None)

    def _update_count(self) -> None:
        shown, total = self.model.rowCount(), len(self.model.all)
        c = self.model.counts()
        sel = len(self.selection.selectedIndexes())
        txt = f"{shown:,} of {total:,}" if shown != total else f"{total:,} photos"
        txt += f" · {c['picks']:,} picks · {c['rejected']:,} rejected"
        if sel > 1:
            txt += f" · {sel} selected"
        self.count.setText(txt)

    # ================================================================ modes
    def set_mode(self, mode: str) -> None:
        if not self.model.all:
            mode = GRID
        self.mode = mode
        self._sync_mode_buttons()
        self._refresh_stack()
        if mode == LOUPE:
            self.view_area.setCurrentIndex(0)
            if not self.current_photo():
                self.select_row(0)
            self._show_current()
            self.loupe.setFocus()
        elif mode == COMPARE:
            self.view_area.setCurrentIndex(1)
            self._reset_compare()
            self.compare_a.setFocus()
        else:
            self.grid.setFocus()
            ix = self.selection.currentIndex()
            if ix.isValid():
                self.grid.scrollTo(ix)

    def _sync_mode_buttons(self) -> None:
        for b in self.view_btns.buttons():
            b.setChecked(b.property("mode") == self.mode)

    def _show_current(self) -> None:
        cur = self.current_photo()
        row = self.selection.currentIndex().row()
        target = self.fullscreen.view if self.fullscreen else self.loupe
        target.set_photo(cur)
        target.caption = self._caption(cur)
        if cur:
            target.prefetch([self.model.photo_at(row + 1), self.model.photo_at(row - 1), self.model.photo_at(row + 2)])

    def _caption(self, ph) -> str:
        if not ph:
            return ""
        r = self.model.row_of(ph.id)
        return f"{ph.original_name} · {r + 1:,} of {self.model.rowCount():,}"

    def _reset_compare(self) -> None:
        rows = sorted({i.row() for i in self.selection.selectedIndexes()})
        cur = self.selection.currentIndex().row()
        if len(rows) >= 2:
            a, b = rows[0], rows[1]
        else:
            a = max(cur, 0)
            b = a + 1 if a + 1 < self.model.rowCount() else max(a - 1, 0)
        self._compare_a_row, self._compare_b_row = a, b
        self._show_compare()

    def _show_compare(self) -> None:
        a = self.model.photo_at(self._compare_a_row)
        b = self.model.photo_at(self._compare_b_row)
        self.compare_a.set_photo(a)
        self.compare_b.set_photo(b, keep_view=True)
        self.compare_b.set_view(self.compare_a.mode, self.compare_a.center.x(), self.compare_a.center.y())
        self.compare_a.caption = "Select · " + (a.original_name if a else "")
        self.compare_b.caption = "Candidate · " + (b.original_name if b else "")
        self.compare_a.update()
        self.compare_b.update()
        if b:
            self.compare_b.prefetch([self.model.photo_at(self._compare_b_row + 1)])

    def toggle_zoom(self) -> None:
        if self.fullscreen:
            self.fullscreen.view.toggle_zoom()
        elif self.mode == LOUPE:
            self.loupe.toggle_zoom()
        elif self.mode == COMPARE:
            self.compare_a.toggle_zoom()

    def toggle_info(self, on: bool) -> None:
        self.info.setVisible(on)
        self.info_btn.setChecked(on)

    def _escape(self) -> None:
        if self.fullscreen:
            self.fullscreen.close()
        elif self.mode != GRID:
            self.set_mode(GRID)

    # ================================================================ fullscreen
    def open_fullscreen(self) -> None:
        if self.fullscreen or not self.model.all:
            return
        if not self.current_photo():
            self.select_row(0)
        self.fullscreen = FullscreenView(self.loader, self._fullscreen_closed)
        self._bind_keys(self.fullscreen, Qt.WindowShortcut)
        self.fullscreen.showFullScreen()
        self._show_current()

    def toggle_fullscreen(self) -> None:
        if self.fullscreen:
            self.fullscreen.close()
        else:
            self.open_fullscreen()

    def _fullscreen_closed(self) -> None:
        self.fullscreen = None
        if self.mode == LOUPE:
            self._show_current()

    # ================================================================ marks
    def mark(self, field: str, value, advance: bool = False, toggle: bool = False) -> None:
        ids = self.selected_ids()
        if not ids:
            return
        if field == "flag" and value != 0:
            toggle = True
        self.model.set_mark(ids, field, value, toggle=toggle)
        if self.fullscreen:
            self.fullscreen.view.update()
        # culling flow: in loupe/fullscreen with one photo, jump to the next after a decision
        if advance and self.auto_advance and len(ids) == 1 and (self.mode == LOUPE or self.fullscreen):
            self.step(1)

    def undo(self) -> None:
        if self.model.undo():
            self.toast.emit("Undone")

    def redo(self) -> None:
        if self.model.redo():
            self.toast.emit("Redone")

    def _marks_changed(self) -> None:
        self._update_info()
        self._update_count()

    # ================================================================ misc
    def _filter_changed(self) -> None:
        cur = self.current_photo()
        f = Filter(flag=self.flag_filter.currentData(), min_rating=self.rating_filter.currentData(),
                   label=self.label_filter.currentData(), kind=self.kind_filter.currentData(),
                   text=self.search.text(), sort=self.sort.currentData())
        self.model.apply_filter(f)
        if cur and self.model.row_of(cur.id) >= 0:
            self.select_photo(cur.id)
        elif self.model.rowCount():
            self.select_row(0)
        else:
            self.info.show_photo(None)
            self.loupe.set_photo(None)
        self._update_count()

    def _set_cell(self, w: int) -> None:
        cell = QSize(w + 12, int(w * 0.72) + 40)
        self.grid_delegate.set_cell(cell)
        self.grid.setGridSize(cell)
        self.grid.doItemsLayout()

    def _open_folder(self) -> None:
        p = self.ctx.catalog.project(self.project_id)
        if p and Path(p.folder).exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(p.folder))

    def hideEvent(self, e):
        if self.fullscreen:
            self.fullscreen.close()
        super().hideEvent(e)
