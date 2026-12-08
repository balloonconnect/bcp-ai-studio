"""Qt stylesheet built from the tokens. Widgets opt in with objectName or the `role` property."""
from __future__ import annotations

from bcp_studio.ui.theme.tokens import C, RADIUS, font_family


def build_stylesheet() -> str:
    f = font_family()
    r = RADIUS
    return f"""
* {{ font-family: "{f}"; font-size: 13px; color: {C.TEXT}; outline: none; }}
QMainWindow, QWidget#Root {{ background: {C.BG_PRIMARY}; }}
QWidget#Page {{ background: {C.BG_PRIMARY}; }}
QToolTip {{ background: {C.BG_ELEVATED}; color: {C.TEXT}; border: 1px solid {C.BORDER_STRONG};
            padding: 4px 8px; border-radius: {r['sm']}px; }}

/* ---------- top bar ---------- */
QFrame#TopBar {{ background: {C.BG_PRIMARY}; border-bottom: 1px solid {C.BORDER}; }}
QLabel#AppMark {{ background: {C.ACCENT}; color: {C.TEXT_ON_ACCENT}; font-weight: 700; font-size: 13px;
                  border-radius: {r['sm']}px; }}
QLabel#AppName {{ font-size: 14px; font-weight: 600; }}
QFrame#TopDivider {{ background: {C.BORDER}; }}
QLineEdit#Search {{ background: {C.BG_SECONDARY}; border: 1px solid {C.BORDER}; border-radius: {r['md']}px;
                    padding: 6px 58px 6px 30px; color: {C.TEXT}; selection-background-color: {C.ACCENT}; }}
QLineEdit#Search:focus {{ border-color: {C.ACCENT}; }}
QLabel#Kbd {{ color: {C.TEXT_SECONDARY}; border: 1px solid {C.BORDER_STRONG}; border-radius: {r['xs']}px;
              padding: 0 4px; font-size: 11px; }}
QLabel#Avatar {{ background: {C.ACCENT_SUBTLE}; color: {C.ACCENT}; border: 1px solid {C.ACCENT};
                 border-radius: 15px; font-size: 12px; font-weight: 600; }}
QLabel#AiStatus {{ background: {C.BG_SECONDARY}; border: 1px solid {C.BORDER}; border-radius: 15px;
                   padding: 0 12px; color: {C.TEXT_SECONDARY}; font-size: 12px; }}

/* ---------- sidebar ---------- */
QFrame#Sidebar {{ background: {C.BG_SECONDARY}; border-right: 1px solid {C.BORDER}; }}
QLabel#SectionLabel {{ color: {C.TEXT_DISABLED}; font-size: 10px; font-weight: 600; letter-spacing: 1px;
                       padding: 14px 12px 6px 12px; }}
QPushButton#NavItem {{ background: transparent; border: none; border-radius: {r['md']}px; text-align: left;
                       padding: 8px 12px; color: {C.TEXT_SECONDARY}; font-size: 13px; }}
QPushButton#NavItem:hover {{ background: {C.BG_PANEL}; color: {C.TEXT}; }}
QPushButton#NavItem:checked {{ background: {C.ACCENT_SUBTLE}; color: {C.TEXT}; font-weight: 600; }}
QPushButton#NavItem:disabled {{ color: {C.TEXT_DISABLED}; }}
QFrame#StorageCard {{ background: {C.BG_PANEL}; border: 1px solid {C.BORDER}; border-radius: {r['lg']}px; }}

/* ---------- buttons ---------- */
QPushButton[role="primary"] {{ background: {C.ACCENT}; color: {C.TEXT_ON_ACCENT}; border: none;
    border-radius: {r['md']}px; padding: 8px 16px; font-weight: 600; }}
QPushButton[role="primary"]:hover {{ background: {C.ACCENT_HOVER}; }}
QPushButton[role="primary"]:disabled {{ background: {C.BG_ELEVATED}; color: {C.TEXT_DISABLED}; }}
QPushButton[role="secondary"] {{ background: {C.BG_PANEL}; color: {C.TEXT}; border: 1px solid {C.BORDER_STRONG};
    border-radius: {r['md']}px; padding: 8px 16px; font-weight: 500; }}
QPushButton[role="secondary"]:hover {{ background: {C.BG_ELEVATED}; }}
QPushButton[role="ghost"] {{ background: transparent; color: {C.TEXT_SECONDARY}; border: none;
    border-radius: {r['md']}px; padding: 6px; }}
QPushButton[role="ghost"]:hover {{ background: {C.BG_PANEL}; color: {C.TEXT}; }}
QPushButton[role="link"] {{ background: transparent; color: {C.ACCENT}; border: none; padding: 0; font-weight: 500; }}

/* ---------- cards & text ---------- */
QFrame[role="card"] {{ background: {C.BG_SECONDARY}; border: 1px solid {C.BORDER}; border-radius: {r['lg']}px; }}
QFrame[role="empty"] {{ background: {C.BG_SECONDARY}; border: 1px dashed {C.BORDER_STRONG}; border-radius: {r['lg']}px; }}
QLabel[role="display"] {{ font-size: 26px; font-weight: 600; }}
QLabel[role="h24"] {{ font-size: 24px; font-weight: 600; }}
QLabel[role="h18"] {{ font-size: 18px; font-weight: 600; }}
QLabel[role="h14"] {{ font-size: 14px; font-weight: 600; }}
QLabel[role="muted"] {{ color: {C.TEXT_SECONDARY}; }}
QLabel[role="caption"] {{ color: {C.TEXT_SECONDARY}; font-size: 11px; }}
QLabel[role="stat"] {{ font-size: 26px; font-weight: 600; }}
QLabel[role="badge"] {{ background: {C.ACCENT_SUBTLE}; color: {C.ACCENT}; border-radius: 10px;
                        padding: 2px 8px; font-size: 11px; font-weight: 600; }}

/* ---------- forms ---------- */
QLineEdit[role="field"] {{ background: {C.BG_PANEL}; border: 1px solid {C.BORDER}; border-radius: {r['md']}px;
    padding: 8px 10px; selection-background-color: {C.ACCENT}; }}
QLineEdit[role="field"]:focus {{ border-color: {C.ACCENT}; }}
QPlainTextEdit[role="field"] {{ background: {C.BG_PANEL}; border: 1px solid {C.BORDER}; border-radius: {r['md']}px;
    padding: 6px 8px; selection-background-color: {C.ACCENT}; }}
QPlainTextEdit[role="field"]:focus {{ border-color: {C.ACCENT}; }}
QComboBox, QDateEdit {{ background: {C.BG_PANEL}; border: 1px solid {C.BORDER}; border-radius: {r['md']}px;
    padding: 7px 10px; min-height: 18px; }}
QComboBox:focus, QDateEdit:focus {{ border-color: {C.ACCENT}; }}
QComboBox::drop-down, QDateEdit::drop-down {{ border: none; width: 24px; }}
QComboBox QAbstractItemView {{ background: {C.BG_ELEVATED}; border: 1px solid {C.BORDER_STRONG};
    selection-background-color: {C.ACCENT_SUBTLE}; selection-color: {C.TEXT}; outline: none; padding: 4px; }}
QCalendarWidget QWidget {{ background: {C.BG_ELEVATED}; alternate-background-color: {C.BG_PANEL}; }}
QCalendarWidget QToolButton {{ color: {C.TEXT}; background: transparent; padding: 4px 8px; }}
QCalendarWidget QAbstractItemView:enabled {{ color: {C.TEXT}; selection-background-color: {C.ACCENT};
    selection-color: {C.TEXT_ON_ACCENT}; }}
QListView#PhotoGrid {{ background: {C.BG_PRIMARY}; border: none; }}
QListView#PhotoGrid::item {{ border-radius: {r['md']}px; padding: 4px; color: {C.TEXT_SECONDARY}; }}
QListView#PhotoGrid::item:selected {{ background: {C.ACCENT_SUBTLE}; color: {C.TEXT}; }}
QListView#PhotoGrid::item:hover {{ background: {C.BG_PANEL}; }}
QFrame#ProjectRow {{ background: {C.BG_SECONDARY}; border: 1px solid {C.BORDER}; border-radius: {r['lg']}px; }}
QFrame#ProjectRow:hover {{ border-color: {C.BORDER_STRONG}; background: {C.BG_PANEL}; }}
QFrame#ProjectCard {{ background: {C.BG_SECONDARY}; border: 1px solid {C.BORDER}; border-radius: {r['lg']}px; }}
QFrame#ProjectCard:hover {{ border-color: {C.ACCENT}; }}
QPushButton#SourceOption {{ background: {C.BG_PANEL}; border: 1px solid {C.BORDER}; border-radius: {r['lg']}px;
    padding: 12px 14px; text-align: left; color: {C.TEXT}; }}
QPushButton#SourceOption:hover {{ border-color: {C.BORDER_STRONG}; }}
QPushButton#SourceOption:checked {{ border: 2px solid {C.ACCENT}; background: {C.ACCENT_SUBTLE}; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid {C.BORDER_STRONG}; border-radius: {r['xs']}px;
    background: {C.BG_PANEL}; }}
QCheckBox::indicator:checked {{ background: {C.ACCENT}; border-color: {C.ACCENT}; }}
QProgressBar {{ background: {C.BG_ELEVATED}; border: none; border-radius: 2px; height: 4px; max-height: 4px; }}
QProgressBar::chunk {{ background: {C.ACCENT}; border-radius: 2px; }}

/* ---------- scroll ---------- */
QScrollArea {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {C.BORDER_STRONG}; border-radius: 3px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {C.BORDER_STRONG}; border-radius: 3px; min-width: 30px; }}

/* ---------- dialogs ---------- */
QDialog {{ background: {C.BG_SECONDARY}; }}
QMessageBox {{ background: {C.BG_SECONDARY}; }}
"""
