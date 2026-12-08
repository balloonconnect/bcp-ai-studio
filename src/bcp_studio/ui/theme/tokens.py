"""Design tokens copied from the Figma file "BCP AI Studio" (collections "BCP / Color" Dark mode
and "BCP / Spacing & Radius"). Keep names identical to Figma so design and code stay in sync."""
from __future__ import annotations

from dataclasses import dataclass


class C:
    # backgrounds
    BG_PRIMARY = "#111315"
    BG_SECONDARY = "#191C20"
    BG_PANEL = "#20242A"
    BG_ELEVATED = "#282D34"
    # accent
    ACCENT = "#F58220"
    ACCENT_HOVER = "#FF9439"
    ACCENT_SUBTLE = "#3A2716"
    # text
    TEXT = "#F5F5F5"
    TEXT_SECONDARY = "#A0A6AE"
    TEXT_DISABLED = "#5C626A"
    TEXT_ON_ACCENT = "#111315"
    # borders
    BORDER = "#343A42"
    BORDER_STRONG = "#4A515B"
    # status
    SUCCESS = "#35B779"
    WARNING = "#E5A13A"
    ERROR = "#E05252"
    INFO = "#5B9BF0"
    # colour labels
    LABEL_RED = "#E05252"
    LABEL_YELLOW = "#E5C23A"
    LABEL_GREEN = "#35B779"
    LABEL_BLUE = "#5B9BF0"
    LABEL_PURPLE = "#9B6BE0"


SPACE = {0: 0, 2: 2, 4: 4, 8: 8, 12: 12, 16: 16, 24: 24, 32: 32, 40: 40, 48: 48, 64: 64}
RADIUS = {"xs": 2, "sm": 4, "md": 6, "lg": 8, "pill": 999}


@dataclass(frozen=True)
class TextStyle:
    size: int
    weight: int  # CSS weight: 400 regular, 500 medium, 600 semibold
    line: int


# Figma text styles (Inter)
TYPE = {
    "display": TextStyle(32, 600, 40),
    "h24": TextStyle(24, 600, 32),
    "h18": TextStyle(18, 600, 26),
    "h14": TextStyle(14, 600, 20),
    "body14": TextStyle(14, 400, 20),
    "body13": TextStyle(13, 400, 18),
    "body13m": TextStyle(13, 500, 18),
    "label12": TextStyle(12, 500, 16),
    "caption11": TextStyle(11, 400, 14),
    "overline10": TextStyle(10, 600, 14),
}

_family: str | None = None


def font_family() -> str:
    """Inter when installed (the Figma font), otherwise Segoe UI, the Windows system font."""
    global _family
    if _family is None:
        try:
            from PySide6.QtGui import QFontDatabase, QGuiApplication

            if QGuiApplication.instance() is None:  # font database needs a running app
                return "Segoe UI"
            fams = set(QFontDatabase.families())
            _family = next((f for f in ("Inter", "Inter Variable", "Segoe UI") if f in fams), "Segoe UI")
        except Exception:
            _family = "Segoe UI"
    return _family
