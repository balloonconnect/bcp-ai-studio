"""Left navigation (Figma component App/Sidebar): sections, nav items, storage card, settings and collapse."""
from __future__ import annotations

import shutil
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QButtonGroup, QFrame, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget

from bcp_studio.ui.icons import icon
from bcp_studio.ui.navigation import NAV, SETTINGS, NavEntry
from bcp_studio.ui.theme import C
from bcp_studio.ui.widgets.common import label

EXPANDED_W = 232
COLLAPSED_W = 64


class NavItem(QPushButton):
    def __init__(self, entry: NavEntry, parent: QWidget | None = None):
        super().__init__(entry.title, parent)
        self.entry = entry
        self.setObjectName("NavItem")
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setIcon(icon(entry.icon, C.TEXT_SECONDARY, active=C.TEXT))
        self.setIconSize(QSize(18, 18))
        self.setMinimumHeight(36)
        tip = entry.title if entry.stage == 0 else f"{entry.title} · arrives in Stage {entry.stage}"
        self.setToolTip(tip)

    def set_collapsed(self, collapsed: bool) -> None:
        self.setText("" if collapsed else self.entry.title)


def _fmt_bytes(n: int) -> str:
    gb = n / 1024**3
    return f"{gb / 1024:.2f} TB" if gb >= 1024 else f"{gb:.0f} GB"


class StorageCard(QFrame):
    """Free space on the drive that holds the projects folder - real numbers from the disk."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("StorageCard")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(6)
        self.title = label("Local storage", "caption")
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setRange(0, 100)
        self.detail = label("", "caption")
        self.detail.setStyleSheet(f"color:{C.TEXT_DISABLED};")
        for w in (self.title, self.bar, self.detail):
            lay.addWidget(w)

    def refresh(self, projects_dir: str) -> None:
        p = Path(projects_dir)
        probe = p if p.exists() else Path(p.anchor or "/")
        try:
            u = shutil.disk_usage(probe)
        except OSError:
            self.title.setText("Local storage")
            self.detail.setText("Drive not found")
            self.bar.setValue(0)
            return
        pct = round(u.used / u.total * 100) if u.total else 0
        self.title.setText(f"Local storage · {pct}%")
        self.bar.setValue(pct)
        self.detail.setText(f"{_fmt_bytes(u.used)} of {_fmt_bytes(u.total)} · {p.anchor or p}")
        self.setToolTip(str(p))


class Sidebar(QFrame):
    navigate = Signal(str)
    collapse_toggled = Signal(bool)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Sidebar")
        self.collapsed = False
        self.items: dict[str, NavItem] = {}
        self.section_labels: list[QLabel] = []
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 6, 8, 10)
        lay.setSpacing(2)

        current = None
        for e in NAV:
            if e.section != current:
                current = e.section
                sl = QLabel(current)
                sl.setObjectName("SectionLabel")
                self.section_labels.append(sl)
                lay.addWidget(sl)
            lay.addWidget(self._add(e))
        lay.addStretch(1)

        self.storage = StorageCard()
        lay.addWidget(self.storage)
        lay.addSpacing(6)
        lay.addWidget(self._add(SETTINGS))

        self.collapse_btn = QPushButton("Collapse sidebar")
        self.collapse_btn.setObjectName("NavItem")
        self.collapse_btn.setIcon(icon("panel_left", C.TEXT_SECONDARY))
        self.collapse_btn.setIconSize(QSize(18, 18))
        self.collapse_btn.setMinimumHeight(36)
        self.collapse_btn.setCursor(Qt.PointingHandCursor)
        self.collapse_btn.setToolTip("Collapse sidebar  [")
        self.collapse_btn.clicked.connect(lambda: self.set_collapsed(not self.collapsed, emit=True))
        lay.addWidget(self.collapse_btn)

        self.setFixedWidth(EXPANDED_W)

    def _add(self, e: NavEntry) -> NavItem:
        it = NavItem(e)
        it.clicked.connect(lambda _=False, k=e.key: self.navigate.emit(k))
        self.group.addButton(it)
        self.items[e.key] = it
        return it

    def select(self, key: str) -> None:
        if key in self.items:
            self.items[key].setChecked(True)

    def set_collapsed(self, collapsed: bool, emit: bool = False) -> None:
        self.collapsed = collapsed
        self.setFixedWidth(COLLAPSED_W if collapsed else EXPANDED_W)
        for it in self.items.values():
            it.set_collapsed(collapsed)
        for sl in self.section_labels:
            sl.setVisible(not collapsed)
        self.storage.setVisible(not collapsed)
        self.collapse_btn.setText("" if collapsed else "Collapse sidebar")
        self.collapse_btn.setToolTip("Expand sidebar  [" if collapsed else "Collapse sidebar  [")
        if emit:
            self.collapse_toggled.emit(collapsed)
