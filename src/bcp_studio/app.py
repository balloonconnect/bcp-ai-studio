"""Entry point: logging, crash dialog, theme, first launch, main window."""
from __future__ import annotations

import logging
import sys

from bcp_studio import APP_ID, APP_NAME, __version__
from bcp_studio.core.logging_setup import install_crash_hook, setup_logging
from bcp_studio.core.settings import Settings

log = logging.getLogger("bcp")


def _set_windows_app_id() -> None:
    """Gives the app its own taskbar icon group on Windows instead of 'python.exe'."""
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(f"BalloonConnect.{APP_ID}")
        except Exception:
            pass


def create_app(argv: list[str] | None = None):
    from PySide6.QtWidgets import QApplication

    from bcp_studio.ui.theme import build_stylesheet

    app = QApplication.instance() or QApplication(argv or sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("Balloon Connect Photography")
    app.setApplicationVersion(__version__)
    app.setStyle("Fusion")
    app.setStyleSheet(build_stylesheet())
    return app


def _show_crash(text: str) -> None:
    from PySide6.QtWidgets import QMessageBox

    from bcp_studio.core import paths

    box = QMessageBox()
    box.setIcon(QMessageBox.Critical)
    box.setWindowTitle(f"{APP_NAME} hit a problem")
    box.setText("Something went wrong. Your photos are safe - the app never edits originals.")
    box.setInformativeText(f"Details were saved to the log folder:\n{paths.logs_dir()}")
    box.setDetailedText(text[-4000:])
    box.exec()


def main(argv: list[str] | None = None) -> int:
    setup_logging()
    _set_windows_app_id()
    log.info("Starting %s %s", APP_NAME, __version__)
    app = create_app(argv)
    install_crash_hook(_show_crash)

    from bcp_studio.ui.first_launch import FirstLaunchDialog
    from bcp_studio.ui.main_window import MainWindow

    settings = Settings.load()
    if not settings.first_run_done:
        if FirstLaunchDialog(settings).exec() != FirstLaunchDialog.Accepted:
            log.info("First launch cancelled")
            return 0

    from bcp_studio.core.db import Catalog
    from bcp_studio.ui.context import AppContext
    from bcp_studio.ui.workers import ThumbService

    catalog = Catalog()
    ctx = AppContext(settings, catalog, ThumbService(catalog.path))
    win = MainWindow(ctx)
    win.show()
    code = app.exec()
    log.info("Exit %s", code)
    return code
