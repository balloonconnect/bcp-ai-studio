"""Background work so the window never freezes: scanning, importing and thumbnails each run on their own thread
with their own catalog connection, and report back through Qt signals."""
from __future__ import annotations

import logging
import threading

from PySide6.QtCore import QObject, QThread, Signal

from bcp_studio.core.db import THUMB_DONE, THUMB_FAILED, Catalog
from bcp_studio.core.importer import ImportOptions, ScanResult, run_import, scan
from bcp_studio.core.thumbs import make_thumbnail, thumb_path

log = logging.getLogger("bcp.workers")


class _Job(QObject):
    progress = Signal(int, int, str)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn):
        super().__init__()
        self._fn = fn
        self.cancel = threading.Event()

    def run(self):
        try:
            self.done.emit(self._fn(self))
        except Exception as e:  # report instead of crashing the app
            log.exception("Background job failed")
            self.failed.emit(str(e))


_ALIVE: set = set()  # running (thread, job) pairs - kept here so Python never frees them mid-run


def start_job(parent: QObject, fn) -> tuple[QThread, _Job]:
    """Runs fn(job) on a new thread. The pair stays referenced until the thread has fully stopped, so callers
    can drop their own references as soon as `done`/`failed` arrives."""
    th = QThread(parent)
    job = _Job(fn)
    job.moveToThread(th)
    th.started.connect(job.run)
    job.done.connect(th.quit)
    job.failed.connect(th.quit)
    pair = (th, job)
    _ALIVE.add(pair)
    th.finished.connect(lambda: _ALIVE.discard(pair))
    th.start()
    return th, job


def scan_job(parent: QObject, source: str, project_id: int, db_path):
    def fn(job: _Job) -> ScanResult:
        cat = Catalog(db_path)
        try:
            return scan(source, cat.known_hashes(project_id), job.progress.emit, job.cancel)
        finally:
            cat.close()
    return start_job(parent, fn)


def import_job(parent: QObject, project_id: int, scan_result: ScanResult, opts: ImportOptions, db_path):
    def fn(job: _Job):
        cat = Catalog(db_path)
        try:
            return run_import(cat, cat.project(project_id), scan_result, opts, job.progress.emit, job.cancel)
        finally:
            cat.close()
    return start_job(parent, fn)


def culling_job(parent: QObject, project_id: int, db_path, workers: int = 3):
    from bcp_studio.core.ai.culling import run_analysis

    def fn(job: _Job):
        cat = Catalog(db_path)
        try:
            return run_analysis(cat, project_id, job.progress.emit, job.cancel, workers)
        finally:
            cat.close()
    return start_job(parent, fn)


class ThumbService(QObject):
    """Always-on thumbnail maker. Call `wake()` after an import; it drains every pending photo."""

    thumb_ready = Signal(int, int)    # photo_id, project_id
    queue_changed = Signal(int)       # photos still waiting

    def __init__(self, db_path, parent: QObject | None = None):
        super().__init__(parent)
        self._db_path = db_path
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="thumbs", daemon=True)
        self._thread.start()
        self._wake.set()

    def wake(self) -> None:
        self._wake.set()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        self._thread.join(timeout=3)

    def _loop(self) -> None:
        cat = Catalog(self._db_path)
        try:
            while not self._stop.is_set():
                self._wake.wait()
                self._wake.clear()
                while not self._stop.is_set():
                    batch = cat.pending_thumbs(limit=50)
                    if not batch:
                        self.queue_changed.emit(0)
                        break
                    left = cat.stats()["pending_thumbs"]
                    for ph in batch:
                        if self._stop.is_set():
                            break
                        try:
                            make_thumbnail(ph.file_path, thumb_path(ph.id), ph.orientation)
                            cat.set_thumb_status(ph.id, THUMB_DONE)
                        except Exception as e:
                            log.warning("Thumbnail failed for %s: %s", ph.file_path, e)
                            cat.set_thumb_status(ph.id, THUMB_FAILED)
                        left -= 1
                        self.thumb_ready.emit(ph.id, ph.project_id)
                        self.queue_changed.emit(max(left, 0))
        finally:
            cat.close()
