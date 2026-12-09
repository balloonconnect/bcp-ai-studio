"""AI Culling (Figma page 09): analyse a project, then review the AI's suggestions with reasons.

The AI only suggests. Flags change when the photographer presses P / X, accepts a suggestion, or presses
"Apply suggestions" (which touches unflagged photos only, as one undoable step)."""
from __future__ import annotations

from PySide6.QtCore import QItemSelectionModel, QSize, Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QButtonGroup, QComboBox, QFrame, QGridLayout, QHBoxLayout, QListView, QProgressBar,
    QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)

from bcp_studio.core.ai.culling import PICK, REJECT, Summary
from bcp_studio.core.ai.vision import faces_available
from bcp_studio.ui.context import AppContext
from bcp_studio.ui.library.delegate import AI_COLORS, AI_WORDS, THUMBS, PhotoDelegate
from bcp_studio.ui.library.model import FLAG_PICK, FLAG_REJECT, Filter, PhotoModel
from bcp_studio.ui.pages.base import Page
from bcp_studio.ui.theme import C
from bcp_studio.ui.widgets.common import Card, EmptyState, StatCard, button, hbox, label
from bcp_studio.ui.workers import culling_job

TABS = [("", "All"), ("pick", "Suggested picks"), ("check", "To check"), ("reject", "Suggested rejects"),
        ("blur", "Focus"), ("eyes", "Eyes"), ("exposure", "Exposure"), ("dup", "Similar frames")]


def _tab(text: str) -> QPushButton:
    b = QPushButton(text)
    b.setCheckable(True)
    b.setCursor(Qt.PointingHandCursor)
    b.setFixedHeight(30)
    b.setStyleSheet(
        f"QPushButton {{ background:transparent; border:1px solid {C.BORDER}; border-radius:15px; padding:0 12px;"
        f" color:{C.TEXT_SECONDARY}; }} QPushButton:hover {{ color:{C.TEXT}; border-color:{C.BORDER_STRONG}; }}"
        f" QPushButton:checked {{ background:{C.ACCENT_SUBTLE}; border-color:{C.ACCENT}; color:{C.TEXT}; font-weight:600; }}")
    return b


class AiPanel(QFrame):
    """Right panel: why the AI suggested what it did, plus quick decisions."""

    decide = Signal(str)  # "accept" | "pick" | "reject" | "clear" | "library"

    def __init__(self):
        super().__init__()
        self.setObjectName("AiPanel")
        self.setFixedWidth(300)
        self.setStyleSheet(f"QFrame#AiPanel {{ background:{C.BG_SECONDARY}; border-left:1px solid {C.BORDER}; }}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)
        self.name = label("", "h14")
        self.badge = label("", None)
        self.reasons = label("", "muted", wrap=True)
        self.flag = label("", "caption")
        lay.addWidget(self.name)
        lay.addWidget(self.badge)
        lay.addWidget(self.reasons)
        lay.addWidget(self.flag)
        self.accept_btn = button("Accept suggestion", "primary", "check")
        self.accept_btn.clicked.connect(lambda: self.decide.emit("accept"))
        pick = button("Pick · P", "secondary")
        pick.clicked.connect(lambda: self.decide.emit("pick"))
        rej = button("Reject · X", "secondary")
        rej.clicked.connect(lambda: self.decide.emit("reject"))
        lay.addWidget(self.accept_btn)
        lay.addLayout(hbox(pick, rej))
        sec = label("MEASUREMENTS", None)
        sec.setStyleSheet(f"color:{C.TEXT_DISABLED}; font-size:10px; font-weight:600; letter-spacing:1px; padding-top:8px;")
        lay.addWidget(sec)
        self.metrics = label("", "caption", wrap=True)
        self.metrics.setTextFormat(Qt.RichText)
        lay.addWidget(self.metrics)
        lay.addStretch(1)
        lib = button("Open in Library · Enter", "secondary", "image")
        lib.clicked.connect(lambda: self.decide.emit("library"))
        lay.addWidget(lib)
        self.show_photo(None, None)

    def show_photo(self, ph, ai: dict | None) -> None:
        self.accept_btn.setEnabled(bool(ph and ai and ai.get("suggestion") in (PICK, REJECT)))
        if ph is None:
            self.name.setText("Select a photo")
            for w in (self.badge, self.reasons, self.flag, self.metrics):
                w.setText("")
            return
        self.name.setText(ph.original_name)
        if not ai:
            self.badge.setText("Not analysed yet")
            self.badge.setStyleSheet("")
            self.reasons.setText("")
            self.metrics.setText("")
        else:
            s = ai["suggestion"]
            col = AI_COLORS.get(s, C.TEXT_SECONDARY)
            self.badge.setText(f"●  AI suggests {AI_WORDS.get(s, s).lower()} · {round((ai['confidence'] or 0) * 100)}% sure")
            self.badge.setStyleSheet(f"color:{col}; font-weight:600;")
            self.reasons.setText("\n".join(f"• {r}" for r in ai["reasons"].split(" · ") if r))
            rows = []
            if ai.get("face_sharpness") is not None:
                rows.append(("Face sharpness", f"{ai['face_sharpness']:.0f}"))
            rows.append(("Detail sharpness", f"{ai['sharpness']:.0f}"))
            rows.append(("Brightness", f"{ai['brightness'] * 100:.0f}% · {ai['clipped_high'] * 100:.0f}% clipped"))
            rows.append(("Faces", f"{ai['faces']}" + (f" · {ai['eyes_closed']} eyes closed" if ai['eyes_closed'] else "")))
            if ai.get("group_size", 1) > 1:
                rows.append(("Similar frames", f"{ai['group_size']}" + (" · this is the best" if ai["is_best"] else "")))
            rows.append(("Score", f"{ai['score']:.0f} / 100"))
            self.metrics.setText("<table cellspacing=3>" + "".join(
                f"<tr><td style='color:{C.TEXT_SECONDARY}; padding-right:10px'>{k}</td><td>{v}</td></tr>" for k, v in rows)
                + "</table>")
        f = {FLAG_PICK: "Your flag: Pick", FLAG_REJECT: "Your flag: Reject"}.get(ph.flag, "Your flag: none yet")
        self.flag.setText(f)


class CullingPage(Page):
    key = "culling"
    open_in_library = Signal(int, int)   # project_id, photo_id
    status = Signal(str)                 # for the top bar AI pill

    def __init__(self, ctx: AppContext):
        super().__init__(scroll=False)
        self.ctx = ctx
        self.project_id: int | None = None
        self.job = None
        self.model = PhotoModel(ctx.catalog, self)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(0)

        # header
        head = QWidget()
        hl = QVBoxLayout(head)
        hl.setContentsMargins(24, 16, 24, 12)
        hl.setSpacing(6)
        self.project_box = QComboBox()
        self.project_box.setMinimumWidth(320)
        self.project_box.currentIndexChanged.connect(self._project_chosen)
        self.lib_btn = button("Review in Library", "secondary", "image")
        self.lib_btn.clicked.connect(lambda: self.project_id and self.open_in_library.emit(self.project_id, 0))
        self.run_btn = button("Analyse photos", "primary", "sparkles")
        self.run_btn.clicked.connect(self.start)
        hl.addLayout(hbox(label("AI Culling", "h24"), 12, self.project_box, None, self.lib_btn, self.run_btn))
        note = "Runs on this PC · no internet, no AI tokens · suggestions never change your flags until you apply them"
        if not faces_available():
            note += " · face and eye checks are off on this computer (install Python 3.12 to turn them on)"
        hl.addWidget(label(note, "caption", wrap=True))
        self.body.addWidget(head)

        self.stack = QStackedWidget()
        self.body.addWidget(self.stack, 1)

        # 0 - no projects
        e = QWidget()
        el = QVBoxLayout(e)
        el.setContentsMargins(24, 8, 24, 24)
        go = button("Go to Projects", "primary", "folder")
        go.clicked.connect(lambda: self.navigate.emit("projects"))
        el.addWidget(EmptyState("sparkles", "Import a shoot first", "AI culling works on a project's photos.", go))
        el.addStretch(1)
        self.stack.addWidget(e)

        # 1 - intro (not analysed yet)
        intro = QWidget()
        il = QVBoxLayout(intro)
        il.setContentsMargins(24, 8, 24, 24)
        card = Card(spacing=10, padding=24)
        card.lay.addWidget(label("What the AI checks", "h18"))
        for line in ("Focus on faces, or on the sharpest detail when there are no faces",
                     "Closed eyes and blinks in group photos (couple poses with closed eyes are marked 'check')",
                     "Very dark or blown-out exposure",
                     "Bursts and near-identical frames, keeping the best of each set"):
            card.lay.addWidget(label(f"•  {line}", "muted", wrap=True))
        self.intro_note = label("", "caption", wrap=True)
        card.lay.addWidget(self.intro_note)
        start = button("Analyse photos", "primary", "sparkles")
        start.clicked.connect(self.start)
        card.lay.addLayout(hbox(start, None))
        il.addWidget(card)
        il.addStretch(1)
        self.stack.addWidget(intro)

        # 2 - running
        run = QWidget()
        rl = QVBoxLayout(run)
        rl.setContentsMargins(24, 8, 24, 24)
        rc = Card(spacing=10, padding=24)
        self.run_title = label("Analysing photos…", "h18")
        self.run_bar = QProgressBar()
        self.run_bar.setTextVisible(False)
        self.run_line = label("", "muted")
        stop = button("Stop", "secondary")
        stop.clicked.connect(self.stop)
        rc.lay.addWidget(self.run_title)
        rc.lay.addWidget(self.run_bar)
        rc.lay.addWidget(self.run_line)
        rc.lay.addWidget(label("You can keep working. Stopping keeps what's done; the next run continues from there.", "caption"))
        rc.lay.addLayout(hbox(None, stop))
        rl.addWidget(rc)
        rl.addStretch(1)
        self.stack.addWidget(run)

        # 3 - results
        res = QWidget()
        rs = QVBoxLayout(res)
        rs.setContentsMargins(0, 0, 0, 0)
        rs.setSpacing(0)
        top = QWidget()
        tl = QVBoxLayout(top)
        tl.setContentsMargins(24, 0, 24, 12)
        tl.setSpacing(12)
        stats = QGridLayout()
        stats.setSpacing(12)
        self.st_pick = StatCard("Suggested picks", "0", "Sharp, eyes open, best of their set")
        self.st_check = StatCard("To check", "0", "Slightly soft, closed eyes, bright or dark")
        self.st_reject = StatCard("Suggested rejects", "0", "")
        self.st_groups = StatCard("Similar sets", "0", "Bursts and near-duplicates")
        for i, c in enumerate((self.st_pick, self.st_check, self.st_reject, self.st_groups)):
            stats.addWidget(c, 0, i)
        tl.addLayout(stats)
        tabs = QHBoxLayout()
        tabs.setSpacing(6)
        self.tab_group = QButtonGroup(self)
        self.tabs: dict[str, QPushButton] = {}
        for key, text in TABS:
            b = _tab(text)
            b.setProperty("key", key)
            b.clicked.connect(lambda _=False, k=key: self.set_view(k))
            self.tab_group.addButton(b)
            self.tabs[key] = b
            tabs.addWidget(b)
        tabs.addStretch(1)
        self.apply_btn = button("Apply suggestions", "primary", "check")
        self.apply_btn.setToolTip("Sets Pick / Reject on photos you haven't flagged yet. One Ctrl+Z undoes it.")
        self.apply_btn.clicked.connect(self.apply_suggestions)
        tabs.addWidget(self.apply_btn)
        tl.addLayout(tabs)
        rs.addWidget(top)

        body = QHBoxLayout()
        body.setSpacing(0)
        self.grid = QListView()
        self.grid.setViewMode(QListView.IconMode)
        self.grid.setResizeMode(QListView.Adjust)
        self.grid.setMovement(QListView.Static)
        self.grid.setUniformItemSizes(True)
        self.grid.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.grid.setMouseTracking(True)
        self.grid.setModel(self.model)
        cell = QSize(232, 200)
        self.grid.setItemDelegate(PhotoDelegate(cell, show_ai=True))
        self.grid.setGridSize(cell)
        self.grid.setStyleSheet(f"QListView {{ background:{C.BG_PRIMARY}; border:none; border-top:1px solid {C.BORDER}; padding:8px; }}")
        self.grid.doubleClicked.connect(lambda _: self._to_library())
        self.selection = self.grid.selectionModel()
        self.selection.currentChanged.connect(lambda *_: self._update_panel())
        body.addWidget(self.grid, 1)
        self.panel = AiPanel()
        self.panel.decide.connect(self._decide)
        body.addWidget(self.panel)
        rs.addLayout(body, 1)
        self.stack.addWidget(res)
        self.model.marks_changed.connect(self._update_panel)

        def k(seq, fn):
            QShortcut(QKeySequence(seq), self, activated=fn, context=Qt.WidgetWithChildrenShortcut)
        k("P", lambda: self._decide("pick"))
        k("X", lambda: self._decide("reject"))
        k("U", lambda: self._decide("clear"))
        k("A", lambda: self._decide("accept"))
        k("Return", self._to_library)
        k("Ctrl+Z", lambda: self.model.undo() and self.toast.emit("Undone"))
        k("Ctrl+Shift+Z", lambda: self.model.redo() and self.toast.emit("Redone"))

    # ---------------------------------------------------------------- projects
    def on_show(self) -> None:
        projects = [p for p in self.ctx.catalog.projects() if p.photo_count]
        self.project_box.blockSignals(True)
        self.project_box.clear()
        for p in projects:
            self.project_box.addItem(f"{p.name} · {p.photo_count:,} photos", p.id)
        idx = next((i for i, p in enumerate(projects) if p.id == self.project_id), 0)
        self.project_box.setCurrentIndex(idx if projects else -1)
        self.project_box.blockSignals(False)
        if not projects:
            self.project_id = None
            self.stack.setCurrentIndex(0)
            self._buttons()
            return
        self.show_project(projects[idx].id)

    def show_project(self, project_id: int) -> None:
        if self.job and self.project_id != project_id:
            return  # keep showing the running project
        self.project_id = project_id
        i = self.project_box.findData(project_id)
        if i >= 0 and i != self.project_box.currentIndex():
            self.project_box.blockSignals(True)
            self.project_box.setCurrentIndex(i)
            self.project_box.blockSignals(False)
        if self.job:
            self.stack.setCurrentIndex(2)
        else:
            self._load_results()
        self._buttons()

    def _project_chosen(self, i: int) -> None:
        pid = self.project_box.itemData(i)
        if pid and not self.job:
            self.show_project(pid)

    def _buttons(self) -> None:
        has = self.project_id is not None
        self.run_btn.setEnabled(has and not self.job)
        self.lib_btn.setEnabled(has)
        self.project_box.setEnabled(not self.job)

    # ---------------------------------------------------------------- run
    def start(self) -> None:
        if self.job or self.project_id is None:
            return
        th, job = culling_job(self, self.project_id, self.ctx.db_path)
        self.job = (th, job)
        self.stack.setCurrentIndex(2)
        self.run_title.setText("Analysing photos…")
        self.run_bar.setRange(0, 0)
        job.progress.connect(self._progress)
        job.done.connect(self._finished)
        job.failed.connect(self._failed)
        self._buttons()
        self.status.emit("AI culling · starting")

    def stop(self) -> None:
        if self.job:
            self.job[1].cancel.set()
            self.run_title.setText("Stopping after the current photos…")

    def _progress(self, done: int, total: int, name: str) -> None:
        self.run_bar.setRange(0, max(total, 1))
        self.run_bar.setValue(done)
        pct = round(done / total * 100) if total else 0
        self.run_line.setText(f"{done:,} of {total:,}" + (f" · {name}" if name else ""))
        self.status.emit(f"AI culling · {pct}%")

    def _finished(self, s: Summary) -> None:
        self.job = None
        self.status.emit("")
        self._buttons()
        self._load_results()
        msg = f"AI culling done · {s.picks} picks, {s.checks} to check, {s.rejects} rejects"
        if s.errors:
            msg += f" · {len(s.errors)} couldn't be read"
        self.toast.emit("AI culling stopped - run again to continue" if s.cancelled else msg)

    def _failed(self, err: str) -> None:
        self.job = None
        self.status.emit("")
        self._buttons()
        self._load_results()
        self.toast.emit(f"AI culling stopped: {err}")

    # ---------------------------------------------------------------- results
    def _load_results(self) -> None:
        if self.project_id is None:
            return
        cur = self._current()
        self.model.load(self.project_id)
        analysed = sum(1 for p in self.model.all if p.id in self.model.ai)
        total = len(self.model.all)
        if not analysed:
            self.stack.setCurrentIndex(1)
            self.intro_note.setText(f"{total:,} photos in this project. Expect roughly 1 minute per 300 photos on a"
                                    " typical PC; thumbnails and editing keep working meanwhile.")
            self.run_btn.setText("Analyse photos")
            return
        self.stack.setCurrentIndex(3)
        self.run_btn.setText("Re-analyse new photos" if analysed < total else "Analyse again")
        c = self.model.ai_counts()
        self.st_pick.value.setText(f"{c['pick']:,}")
        self.st_check.value.setText(f"{c['check']:,}")
        self.st_reject.value.setText(f"{c['reject']:,}")
        from bcp_studio.ui.library.model import AI_VIEWS

        rej = [a for a in self.model.ai.values() if a["suggestion"] == "reject"]
        why = {k: sum(1 for a in rej if AI_VIEWS[k](a)) for k in ("blur", "eyes", "exposure", "dup")}
        self.st_reject.note.setText(" · ".join(f"{n} {w}" for w, n in (("focus", why["blur"]), ("eyes", why["eyes"]),
                                    ("exposure", why["exposure"]), ("weaker duplicate", why["dup"])) if n) or "None")
        groups = len({a['group_id'] for a in self.model.ai.values() if a['group_size'] > 1})
        self.st_groups.value.setText(f"{groups:,}")
        self.st_groups.note.setText(f"{c['dup']:,} photos in similar sets")
        names = dict(TABS)
        for key, b in self.tabs.items():
            n = len(self.model.all) if key == "" else c[key]
            b.setText(f"{names[key]}  {n:,}")
        if analysed < total:
            self.st_pick.note.setText(f"{total - analysed:,} new photos not analysed yet")
        self.set_view(self.model.filter.ai if self.model.filter.ai in self.tabs else "", keep=cur)

    def set_view(self, key: str, keep=None) -> None:
        for k, b in self.tabs.items():
            b.setChecked(k == key)
        self.model.apply_filter(Filter(ai=key))  # capture-time order keeps bursts together
        target = keep.id if keep else None
        r = self.model.row_of(target) if target else -1
        r = r if r >= 0 else 0
        if self.model.rowCount():
            ix = self.model.index(r)
            self.selection.setCurrentIndex(ix, QItemSelectionModel.ClearAndSelect)
            self.grid.scrollTo(ix)
        self._update_panel()

    def _current(self):
        ix = self.selection.currentIndex()
        return self.model.photo_at(ix.row()) if ix.isValid() else None

    def _update_panel(self) -> None:
        ph = self._current()
        self.panel.show_photo(ph, self.model.ai.get(ph.id) if ph else None)

    def _selected_ids(self) -> list[int]:
        ids = [self.model.rows[i.row()].id for i in self.selection.selectedIndexes() if i.row() < len(self.model.rows)]
        cur = self._current()
        return ids or ([cur.id] if cur else [])

    def _decide(self, what: str) -> None:
        if what == "library":
            self._to_library()
            return
        ids = self._selected_ids()
        if not ids:
            return
        if what == "accept":
            vals = {}
            for i in ids:
                s = self.model.ai.get(i, {}).get("suggestion")
                if s == PICK:
                    vals[i] = FLAG_PICK
                elif s == REJECT:
                    vals[i] = FLAG_REJECT
            if vals:
                self.model.set_values("flag", vals)
        elif what in ("pick", "reject"):
            self.model.set_mark(ids, "flag", FLAG_PICK if what == "pick" else FLAG_REJECT, toggle=True)
        elif what == "clear":
            self.model.set_mark(ids, "flag", 0)
        if len(ids) == 1 and what != "clear":
            r = self.selection.currentIndex().row() + 1
            if r < self.model.rowCount():
                self.selection.setCurrentIndex(self.model.index(r), QItemSelectionModel.ClearAndSelect)

    def apply_suggestions(self) -> None:
        vals = {}
        for p in self.model.all:
            a = self.model.ai.get(p.id)
            if not a or p.flag != 0:
                continue  # never overwrite the photographer's own decisions
            if a["suggestion"] == PICK:
                vals[p.id] = FLAG_PICK
            elif a["suggestion"] == REJECT:
                vals[p.id] = FLAG_REJECT
        n = self.model.set_values("flag", vals)
        picks = sum(v == FLAG_PICK for v in vals.values())
        self.toast.emit(f"Applied to {n} unflagged photos: {picks} picks, {n - picks} rejects · Ctrl+Z to undo"
                        if n else "Nothing to apply - every suggested photo already has your flag")
        if self.project_id:
            self.ctx.catalog.update_project(self.project_id, status="Culling")

    def _to_library(self) -> None:
        ph = self._current()
        if self.project_id:
            self.open_in_library.emit(self.project_id, ph.id if ph else 0)

    def on_thumb_ready(self, photo_id: int, project_id: int) -> None:
        if project_id == self.project_id:
            THUMBS.drop(photo_id)
            self.model.refresh_photo(photo_id)
