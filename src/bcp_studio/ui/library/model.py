"""The photo list shared by grid, filmstrip, loupe and compare: filtering, sorting, marks and undo."""
from __future__ import annotations

from dataclasses import dataclass, field

from PySide6.QtCore import QAbstractListModel, QModelIndex, Qt, Signal

from bcp_studio.core.db import Catalog, Photo

PHOTO_ROLE = Qt.UserRole + 1
AI_ROLE = Qt.UserRole + 2

# AI views for the culling screen: name -> test on the analysis row
AI_VIEWS = {
    "pick": lambda a: a["suggestion"] == "pick",
    "check": lambda a: a["suggestion"] == "check",
    "reject": lambda a: a["suggestion"] == "reject",
    "blur": lambda a: "focus" in a["reasons"] or "soft" in a["reasons"],
    "eyes": lambda a: "blinked" in a["reasons"] or "Eyes closed" in a["reasons"],
    "exposure": lambda a: any(k in a["reasons"] for k in ("dark", "Underexposed", "Highlights", "Bright")),
    "dup": lambda a: a["group_size"] > 1,
}

FLAG_PICK, FLAG_NONE, FLAG_REJECT = 1, 0, -1
LABELS = ["red", "yellow", "green", "blue", "purple"]  # keys 6, 7, 8, 9 then purple from the menu


@dataclass
class Filter:
    flag: str = "all"          # all | picks | rejected | unflagged | not_rejected
    min_rating: int = 0
    label: str = ""            # "" = any, or one of LABELS
    kind: str = "all"          # all | raw | jpg
    text: str = ""
    sort: str = "time"         # time | name | rating | ai
    ai: str = ""               # "" or a key of AI_VIEWS

    def active(self) -> bool:
        return (self.flag, self.min_rating, self.label, self.kind, self.text.strip()) != ("all", 0, "", "all", "")

    def accepts(self, p: Photo) -> bool:
        if self.flag == "picks" and p.flag != FLAG_PICK:
            return False
        if self.flag == "rejected" and p.flag != FLAG_REJECT:
            return False
        if self.flag == "unflagged" and p.flag != FLAG_NONE:
            return False
        if self.flag == "not_rejected" and p.flag == FLAG_REJECT:
            return False
        if p.rating < self.min_rating:
            return False
        if self.label and p.color_label != self.label:
            return False
        if self.kind == "raw" and not p.is_raw:
            return False
        if self.kind == "jpg" and p.is_raw:
            return False
        t = self.text.strip().lower()
        if t and t not in p.original_name.lower() and t not in (p.camera or "").lower() and t not in (p.lens or "").lower():
            return False
        return True


@dataclass
class _Undo:
    field: str
    before: dict[int, object] = field(default_factory=dict)
    after: object = None


class PhotoModel(QAbstractListModel):
    marks_changed = Signal()     # counts / info panel should refresh
    filter_changed = Signal()

    def __init__(self, catalog: Catalog, parent=None):
        super().__init__(parent)
        self.catalog = catalog
        self.project_id: int | None = None
        self.all: list[Photo] = []
        self.rows: list[Photo] = []
        self.by_id: dict[int, Photo] = {}
        self.filter = Filter()
        self.ai: dict[int, dict] = {}
        self._undo: list[_Undo] = []
        self._redo: list[_Undo] = []

    # --- loading --------------------------------------------------------
    def load(self, project_id: int) -> None:
        self.project_id = project_id
        self.all = self.catalog.photos(project_id)
        self.ai = self.catalog.analyses(project_id)
        self.by_id = {p.id: p for p in self.all}
        if project_id != getattr(self, "_last_pid", None):
            self._undo.clear()
            self._redo.clear()
        self._last_pid = project_id
        self.apply_filter()

    def apply_filter(self, f: Filter | None = None) -> None:
        if f is not None:
            self.filter = f
        self.beginResetModel()
        rows = [p for p in self.all if self.filter.accepts(p)]
        if self.filter.ai:
            test = AI_VIEWS[self.filter.ai]
            rows = [p for p in rows if p.id in self.ai and test(self.ai[p.id])]
        if self.filter.sort == "ai":
            order = {"reject": 0, "check": 1, "pick": 2}
            rows.sort(key=lambda p: (order.get(self.ai.get(p.id, {}).get("suggestion"), 3),
                                     self.ai.get(p.id, {}).get("score") or 0))
        elif self.filter.sort == "name":
            rows.sort(key=lambda p: p.original_name.lower())
        elif self.filter.sort == "rating":
            rows.sort(key=lambda p: (-p.rating, -p.flag, p.capture_time or "", p.original_name))
        self.rows = rows
        self.endResetModel()
        self.filter_changed.emit()

    # --- Qt model -------------------------------------------------------
    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index: QModelIndex, role=Qt.DisplayRole):
        if not index.isValid() or index.row() >= len(self.rows):
            return None
        p = self.rows[index.row()]
        if role == PHOTO_ROLE:
            return p
        if role == AI_ROLE:
            return self.ai.get(p.id)
        if role == Qt.DisplayRole:
            return p.original_name
        if role == Qt.ToolTipRole:
            return p.original_name
        return None

    def photo_at(self, row: int) -> Photo | None:
        return self.rows[row] if 0 <= row < len(self.rows) else None

    def row_of(self, photo_id: int) -> int:
        for i, p in enumerate(self.rows):
            if p.id == photo_id:
                return i
        return -1

    def refresh_photo(self, photo_id: int) -> None:
        r = self.row_of(photo_id)
        if r >= 0:
            ix = self.index(r)
            self.dataChanged.emit(ix, ix)

    # --- counts for the filter bar --------------------------------------
    def ai_counts(self) -> dict:
        return {k: sum(1 for p in self.all if p.id in self.ai and t(self.ai[p.id])) for k, t in AI_VIEWS.items()}

    def counts(self) -> dict:
        a = self.all
        return {
            "all": len(a),
            "picks": sum(p.flag == FLAG_PICK for p in a),
            "rejected": sum(p.flag == FLAG_REJECT for p in a),
            "unflagged": sum(p.flag == FLAG_NONE for p in a),
            "rated": sum(p.rating > 0 for p in a),
        }

    # --- marks ------------------------------------------------------------
    def set_mark(self, photo_ids: list[int], field: str, value, toggle: bool = False) -> None:
        """Rating 0-5, flag -1/0/1 or colour label. `toggle`: pressing the same key again clears it."""
        ids = [i for i in photo_ids if i in self.by_id]
        if not ids:
            return
        if toggle and all(getattr(self.by_id[i], field) == value for i in ids):
            value = 0 if field != "color_label" else ""
        before = self.catalog.set_marks(ids, field, value)
        self._apply(field, {i: value for i in ids})
        self._undo.append(_Undo(field, before, value))
        self._redo.clear()
        del self._undo[:-200]

    def set_values(self, field: str, values: dict[int, object]) -> int:
        """Different values for different photos as ONE undo step (used by Apply AI suggestions)."""
        values = {i: v for i, v in values.items() if i in self.by_id}
        if not values:
            return 0
        before: dict[int, object] = {}
        for v in set(values.values()):
            before.update(self.catalog.set_marks([i for i, x in values.items() if x == v], field, v))
        self._apply(field, values)
        self._undo.append(_Undo(field, before, dict(values)))
        self._redo.clear()
        return len(values)

    def _apply(self, field: str, values: dict[int, object]) -> None:
        for pid, v in values.items():
            p = self.by_id.get(pid)
            if p:
                setattr(p, field, v)
                self.refresh_photo(pid)
        # a photo that no longer matches the filter stays visible until the filter is re-applied,
        # so the selection doesn't jump while culling (same as Lightroom)
        self.marks_changed.emit()

    def undo(self) -> bool:
        if not self._undo:
            return False
        u = self._undo.pop()
        self.catalog.restore_marks(u.field, u.before)
        self._apply(u.field, u.before)
        self._redo.append(u)
        return True

    def redo(self) -> bool:
        if not self._redo:
            return False
        u = self._redo.pop()
        after = u.after if isinstance(u.after, dict) else {i: u.after for i in u.before}
        for v in set(after.values()):
            self.catalog.set_marks([i for i, x in after.items() if x == v], u.field, v)
        self._apply(u.field, after)
        self._undo.append(u)
        return True
