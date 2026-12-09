import time

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from bcp_studio.core.db import Catalog
from bcp_studio.core.importer import ImportOptions, run_import, scan
from bcp_studio.core.previews import PREVIEW_SIZE, ensure_preview, open_full
from bcp_studio.core.projects import create_project
from bcp_studio.core.settings import Settings
from bcp_studio.ui.library.model import FLAG_PICK, FLAG_REJECT, Filter, PhotoModel
from tests.helpers import make_card, make_jpeg


@pytest.fixture
def cat():
    c = Catalog()
    yield c
    c.close()


@pytest.fixture
def pid(cat, tmp_path):
    p = create_project(cat, tmp_path / "projects", client="Test", shoot_type="Wedding", shoot_date="2026-11-27")
    run_import(cat, cat.project(p), scan(make_card(tmp_path / "card", 6)), ImportOptions())
    return p


def test_marks_persist_and_undo(qapp, cat, pid):
    m = PhotoModel(cat)
    m.load(pid)
    ids = [p.id for p in m.rows[:2]]
    m.set_mark(ids, "rating", 4)
    m.set_mark(ids[:1], "flag", FLAG_PICK)
    assert [p.rating for p in cat.photos(pid)[:2]] == [4, 4]
    assert cat.photo(ids[0]).flag == FLAG_PICK
    m.undo()
    assert cat.photo(ids[0]).flag == 0
    m.undo()
    assert cat.photo(ids[0]).rating == 0 and m.by_id[ids[0]].rating == 0
    m.redo()
    assert cat.photo(ids[1]).rating == 4


def test_flag_toggle(qapp, cat, pid):
    m = PhotoModel(cat)
    m.load(pid)
    i = m.rows[0].id
    m.set_mark([i], "flag", FLAG_REJECT, toggle=True)
    assert m.by_id[i].flag == FLAG_REJECT
    m.set_mark([i], "flag", FLAG_REJECT, toggle=True)
    assert m.by_id[i].flag == 0


def test_filters_and_sort(qapp, cat, pid):
    m = PhotoModel(cat)
    m.load(pid)
    a, b, c = (p.id for p in m.rows[:3])
    m.set_mark([a], "flag", FLAG_PICK)
    m.set_mark([b], "flag", FLAG_REJECT)
    m.set_mark([c], "rating", 5)
    m.set_mark([c], "color_label", "green")
    m.apply_filter(Filter(flag="picks"))
    assert [p.id for p in m.rows] == [a]
    m.apply_filter(Filter(flag="not_rejected"))
    assert b not in [p.id for p in m.rows] and m.rowCount() == 5
    m.apply_filter(Filter(min_rating=3))
    assert [p.id for p in m.rows] == [c]
    m.apply_filter(Filter(label="green"))
    assert [p.id for p in m.rows] == [c]
    m.apply_filter(Filter(text="dsc_1002"))
    assert m.rowCount() == 1
    m.apply_filter(Filter(kind="raw"))
    assert m.rowCount() == 0
    m.apply_filter(Filter(sort="rating"))
    assert m.rows[0].id == c
    assert m.counts() == {"all": 6, "picks": 1, "rejected": 1, "unflagged": 4, "rated": 1}


def test_preview_and_full(tmp_path):
    src = make_jpeg(tmp_path / "p.jpg", 1, orientation=6)
    out = ensure_preview(99, src, 6)
    from PIL import Image

    w, h = Image.open(out).size
    assert max(w, h) <= PREVIEW_SIZE and h > w
    full = open_full(src, 6)
    assert full.size == (400, 600)
    assert ensure_preview(99, src, 6) == out  # cached


class StubThumbs:
    def wake(self):
        pass


@pytest.fixture
def win(qapp, tmp_path, cat, pid):
    from bcp_studio.ui.context import AppContext
    from bcp_studio.ui.main_window import MainWindow

    for old in QApplication.topLevelWidgets():  # windows left by earlier tests would steal the keyboard
        old.close()
    s = Settings(first_run_done=True, photographer_name="Vignesh", projects_dir=str(tmp_path / "projects"))
    w = MainWindow(AppContext(s, cat, StubThumbs()))
    w.show()
    w.raise_()
    w.activateWindow()
    QTest.qWaitForWindowActive(w, 2000)
    w.open_project(pid)
    yield w
    w.close()


def _keys(widget, *keys):
    for k in keys:
        QTest.keyClick(widget, k)
        QApplication.processEvents()


def test_keyboard_culling_in_loupe(win, cat, pid):
    page = win.project_page
    assert page.model.rowCount() == 6
    _keys(page.grid, Qt.Key_E)
    assert page.mode == "loupe"
    first = page.current_photo().id
    _keys(page.loupe, Qt.Key_P)          # pick and auto-advance
    assert cat.photo(first).flag == FLAG_PICK
    second = page.current_photo().id
    assert second != first
    _keys(page.loupe, Qt.Key_X)          # reject
    assert cat.photo(second).flag == FLAG_REJECT
    _keys(page.loupe, Qt.Key_Left, Qt.Key_3)
    assert cat.photo(second).rating == 3
    _keys(page.loupe, Qt.Key_8)          # green label (no advance)
    assert cat.photo(page.current_photo().id).color_label == "green"
    QTest.keyClick(page.loupe, Qt.Key_Z, Qt.ControlModifier)
    assert cat.photo(page.current_photo().id).color_label == ""
    _keys(page.loupe, Qt.Key_Escape)
    assert page.mode == "grid"
    assert "1 picks · 1 rejected" in page.count.text()


def test_grid_marks_apply_to_selection(win, cat, pid):
    page = win.project_page
    page.grid.setFocus()
    page.grid.selectAll()
    _keys(page.grid, Qt.Key_2)
    assert all(p.rating == 2 for p in cat.photos(pid))
    assert page.mode == "grid"


def test_compare_and_fullscreen(win):
    page = win.project_page
    page.select_row(1)
    _keys(page.grid, Qt.Key_C)
    assert page.mode == "compare"
    assert page.compare_a.photo.id == page.model.rows[1].id
    assert page.compare_b.photo.id == page.model.rows[2].id
    page.step(1)
    assert page.compare_b.photo.id == page.model.rows[3].id
    page.open_fullscreen()
    assert page.fullscreen is not None and page.fullscreen.view.photo is not None
    page.toggle_fullscreen()
    QApplication.processEvents()
    assert page.fullscreen is None


def test_filter_bar(win):
    page = win.project_page
    page.model.set_mark([page.model.rows[0].id], "flag", FLAG_PICK)
    page.flag_filter.setCurrentIndex(1)  # Picks
    assert page.model.rowCount() == 1
    assert page.count.text().startswith("1 of 6")
    page.flag_filter.setCurrentIndex(0)
    assert page.model.rowCount() == 6


def test_loupe_loads_sharp_preview(win, qapp):
    page = win.project_page
    page.set_mode("loupe")
    t = time.time()
    while page.loupe.status and time.time() - t < 10:
        qapp.processEvents()
        time.sleep(0.02)
    assert page.loupe.status == ""
    assert page.loupe.pix is not None and page.loupe.pix.width() == 600
    page.loupe.toggle_zoom()
    t = time.time()
    while page.loupe.full is None and time.time() - t < 10:
        qapp.processEvents()
        time.sleep(0.02)
    assert page.loupe.mode == "100" and page.loupe.full is not None


def test_culling_screen(win, qapp, cat, pid):
    page = win.culling_page
    page.project_id = pid
    win.go("culling")
    assert page.stack.currentIndex() == 1          # not analysed yet
    page.start()
    t = time.time()
    while page.job and time.time() - t < 60:
        qapp.processEvents()
        time.sleep(0.02)
    assert page.stack.currentIndex() == 3
    assert len(page.model.ai) == 6
    page.apply_suggestions()
    flagged = [p for p in cat.photos(pid) if p.flag != 0]
    picks = sum(1 for a in page.model.ai.values() if a["suggestion"] == "pick")
    assert sum(p.flag == FLAG_PICK for p in flagged) == picks
    page.model.undo()                               # one undo reverts the whole batch
    assert all(p.flag == 0 for p in cat.photos(pid))
    page.set_view("reject")
    assert all(page.model.ai[p.id]["suggestion"] == "reject" for p in page.model.rows)
