"""Right-hand info panel (Figma component Metadata Panel): marks you can click, then file and camera details."""
from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QFormLayout, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from bcp_studio.core.media import format_exposure, human_bytes
from bcp_studio.ui.library.delegate import LABEL_COLORS, star_path
from bcp_studio.ui.library.model import FLAG_PICK, FLAG_REJECT
from bcp_studio.ui.theme import C
from bcp_studio.ui.widgets.common import label


class StarBar(QWidget):
    rated = Signal(int)

    def __init__(self):
        super().__init__()
        self.value = 0
        self.setFixedSize(5 * 22, 22)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Rating · keys 0–5")

    def set_value(self, v: int) -> None:
        self.value = v
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        for i in range(5):
            p.setBrush(QColor(C.ACCENT if i < self.value else C.BORDER_STRONG))
            p.drawPolygon(star_path(11 + i * 22, 11, 8.5))

    def mouseReleaseEvent(self, e):
        n = int(e.position().x() // 22) + 1
        self.rated.emit(0 if n == self.value else n)


def _chip(text: str, tip: str) -> QPushButton:
    b = QPushButton(text)
    b.setCheckable(True)
    b.setToolTip(tip)
    b.setCursor(Qt.PointingHandCursor)
    b.setFixedHeight(28)
    b.setStyleSheet(
        f"QPushButton {{ background:{C.BG_PANEL}; border:1px solid {C.BORDER}; border-radius:6px; padding:0 10px; color:{C.TEXT_SECONDARY}; }}"
        f"QPushButton:checked {{ background:{C.ACCENT_SUBTLE}; border-color:{C.ACCENT}; color:{C.TEXT}; }}")
    return b


class InfoPanel(QFrame):
    mark = Signal(str, object)  # field, value

    def __init__(self):
        super().__init__()
        self.setObjectName("InfoPanel")
        self.setFixedWidth(280)
        self.setStyleSheet(f"QFrame#InfoPanel {{ background:{C.BG_SECONDARY}; border-left:1px solid {C.BORDER}; }}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)

        self.name = label("", "h14")
        self.name.setWordWrap(True)
        self.when = label("", "caption")
        lay.addWidget(self.name)
        lay.addWidget(self.when)
        self.ai_line = label("", "caption", wrap=True)
        lay.addWidget(self.ai_line)

        lay.addWidget(self._section("RATING"))
        self.stars = StarBar()
        self.stars.rated.connect(lambda v: self.mark.emit("rating", v))
        lay.addWidget(self.stars)

        lay.addWidget(self._section("FLAG"))
        flags = QHBoxLayout()
        flags.setSpacing(6)
        self.pick = _chip("✓  Pick", "Pick · P")
        self.reject = _chip("✕  Reject", "Reject · X")
        self.pick.clicked.connect(lambda: self.mark.emit("flag", FLAG_PICK if self.pick.isChecked() else 0))
        self.reject.clicked.connect(lambda: self.mark.emit("flag", FLAG_REJECT if self.reject.isChecked() else 0))
        flags.addWidget(self.pick)
        flags.addWidget(self.reject)
        flags.addStretch(1)
        lay.addLayout(flags)

        lay.addWidget(self._section("COLOUR LABEL"))
        labels = QHBoxLayout()
        labels.setSpacing(6)
        self.label_btns: dict[str, QPushButton] = {}
        keys = {"red": "6", "yellow": "7", "green": "8", "blue": "9", "purple": ""}
        for name, col in LABEL_COLORS.items():
            b = QPushButton()
            b.setCheckable(True)
            b.setFixedSize(24, 24)
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(name.title() + (f" · {keys[name]}" if keys[name] else ""))
            b.setStyleSheet(f"QPushButton {{ background:{col}; border-radius:5px; border:2px solid {C.BG_SECONDARY}; }}"
                            f"QPushButton:checked {{ border:2px solid {C.TEXT}; }}")
            b.clicked.connect(lambda _=False, n=name: self.mark.emit("color_label", n if self.label_btns[n].isChecked() else ""))
            self.label_btns[name] = b
            labels.addWidget(b)
        labels.addStretch(1)
        lay.addLayout(labels)

        lay.addWidget(self._section("CAMERA"))
        self.form = QFormLayout()
        self.form.setSpacing(6)
        self.form.setLabelAlignment(Qt.AlignLeft)
        self.fields: dict[str, QLabel] = {}
        for k in ("Camera", "Lens", "Exposure", "Size", "File", "Folder"):
            v = label("", None)
            v.setWordWrap(True)
            v.setTextInteractionFlags(Qt.TextSelectableByMouse)
            self.fields[k] = v
            self.form.addRow(label(k, "caption"), v)
        lay.addLayout(self.form)
        lay.addStretch(1)
        self.multi = label("", "caption")
        lay.addWidget(self.multi)
        self.show_photo(None)

    def _section(self, t: str) -> QLabel:
        lb = QLabel(t)
        lb.setObjectName("SectionLabel")
        lb.setStyleSheet(f"color:{C.TEXT_DISABLED}; font-size:10px; font-weight:600; letter-spacing:1px; padding-top:6px;")
        return lb

    def show_photo(self, ph, selected_count: int = 1, ai: dict | None = None) -> None:
        from bcp_studio.ui.library.delegate import AI_COLORS, AI_WORDS

        if ph is not None and ai and ai.get("suggestion") in AI_COLORS:
            col = AI_COLORS[ai["suggestion"]]
            self.ai_line.setText(f"<span style='color:{col}; font-weight:600'>AI: {AI_WORDS[ai['suggestion']]}</span>"
                                 f" · {ai['reasons']}")
            self.ai_line.show()
        else:
            self.ai_line.hide()
        enabled = ph is not None
        for w in (self.stars, self.pick, self.reject, *self.label_btns.values()):
            w.setEnabled(enabled)
        if ph is None:
            self.name.setText("No photo selected")
            self.when.setText("")
            for v in self.fields.values():
                v.setText("")
            self.multi.setText("")
            return
        self.name.setText(ph.original_name)
        when = ""
        if ph.capture_time:
            try:
                d = datetime.fromisoformat(ph.capture_time)
                when = f"{d.day} {d:%b %Y} · {d:%I:%M:%S %p}".replace(" 0", " ")
            except ValueError:
                when = ph.capture_time
        self.when.setText(when)
        self.stars.set_value(ph.rating)
        self.pick.setChecked(ph.flag == FLAG_PICK)
        self.reject.setChecked(ph.flag == FLAG_REJECT)
        for n, b in self.label_btns.items():
            b.setChecked(ph.color_label == n)
        self.fields["Camera"].setText(ph.camera or "—")
        self.fields["Lens"].setText(ph.lens or "—")
        self.fields["Exposure"].setText(format_exposure(ph) or "—")
        dims = f"{max(ph.width, ph.height)} × {min(ph.width, ph.height)}" if ph.width and ph.height else ""
        mp = f" · {ph.width * ph.height / 1e6:.0f} MP" if ph.width and ph.height else ""
        self.fields["Size"].setText((dims + mp + " · " if dims else "") + human_bytes(ph.file_size))
        self.fields["File"].setText(f"{ph.ext.upper()}{' · RAW' if ph.is_raw else ''}")
        self.fields["Folder"].setText(ph.file_path.rsplit("\\", 1)[0].rsplit("/", 1)[0])
        self.multi.setText(f"{selected_count} photos selected · marks apply to all" if selected_count > 1 else "")

