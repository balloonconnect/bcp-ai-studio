"""Rotating log file plus a crash hook, so any error on a client's PC can be traced."""
from __future__ import annotations

import logging
import sys
import traceback
from logging.handlers import RotatingFileHandler
from typing import Callable

from bcp_studio.core import paths

log = logging.getLogger("bcp")
_crash_callback: Callable[[str], None] | None = None


def setup_logging(level: int = logging.INFO) -> None:
    root = logging.getLogger("bcp")
    if root.handlers:
        return
    root.setLevel(level)
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s")
    fh = RotatingFileHandler(paths.logs_dir() / "bcp-studio.log", maxBytes=2_000_000, backupCount=5, encoding="utf-8")
    fh.setFormatter(fmt)
    root.addHandler(fh)
    sh = logging.StreamHandler(sys.stderr)
    sh.setFormatter(fmt)
    root.addHandler(sh)


def install_crash_hook(on_crash: Callable[[str], None] | None = None) -> None:
    """Log every uncaught error; optionally show it to the user instead of the app vanishing."""
    global _crash_callback
    _crash_callback = on_crash

    def hook(exc_type, exc, tb):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc, tb)
            return
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        log.critical("Uncaught error\n%s", text)
        if _crash_callback:
            try:
                _crash_callback(text)
            except Exception:  # never let the crash dialog crash
                log.exception("Crash dialog failed")

    sys.excepthook = hook
