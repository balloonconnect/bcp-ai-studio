from datetime import datetime

from bcp_studio.core.settings import Settings
from bcp_studio.ui.navigation import NAV
from bcp_studio.ui.pages.dashboard import greeting
from bcp_studio.ui.theme import C, build_stylesheet


def test_tokens_match_figma():
    assert C.ACCENT == "#F58220"
    assert C.BG_PRIMARY == "#111315"
    assert "#F58220" in build_stylesheet()


def test_greeting():
    assert greeting(datetime(2026, 12, 8, 9)) == "Good morning"
    assert greeting(datetime(2026, 12, 8, 14)) == "Good afternoon"
    assert greeting(datetime(2026, 12, 8, 21)) == "Good evening"


class StubThumbs:
    def wake(self):
        pass


def _window(qapp, **kw):
    from bcp_studio.core.db import Catalog
    from bcp_studio.ui.context import AppContext
    from bcp_studio.ui.main_window import MainWindow

    s = Settings(first_run_done=True, photographer_name="Vignesh Kannan", **kw)
    return MainWindow(AppContext(s, Catalog(), StubThumbs())), s


def test_every_screen_opens(qapp):
    w, _ = _window(qapp)
    for e in NAV + [type(NAV[0])("settings", "Settings", "settings", "", 0)]:  # noqa: E501
        w.go(e.key)
        assert w.current_key() == e.key
        assert w.sidebar.items[e.key].isChecked()


def test_identity_in_top_bar(qapp):
    w, _ = _window(qapp)
    assert w.top.avatar.text() == "VK"
    w.go("dashboard")
    assert w.pages["dashboard"].title.text().endswith("Vignesh")


def test_sidebar_collapse(qapp):
    w, s = _window(qapp)
    w.sidebar.set_collapsed(True, emit=True)
    assert w.sidebar.width() == 64
    assert s.sidebar_collapsed is True
    assert w.sidebar.items["projects"].text() == ""
    w.sidebar.set_collapsed(False, emit=True)
    assert w.sidebar.items["projects"].text() == "Projects"


def test_settings_save(qapp, tmp_path):
    w, s = _window(qapp)
    w.go("settings")
    page = w.pages["settings"]
    page.name.setText("Aswini K")
    page.projects.setText(str(tmp_path / "shoots"))
    page.save()
    assert (tmp_path / "shoots").is_dir()
    assert Settings.load().photographer_name == "Aswini K"
    assert w.top.avatar.text() == "AK"


def test_last_page_restored(qapp):
    w, s = _window(qapp, last_page="culling")
    assert w.current_key() == "culling"


def test_first_launch_requires_name(qapp, tmp_path):
    from bcp_studio.ui.first_launch import FirstLaunchDialog

    s = Settings()
    d = FirstLaunchDialog(s)
    d.name.setText("")
    d._accept()
    assert s.first_run_done is False
    d.name.setText("Vignesh")
    d.projects.setText(str(tmp_path / "p"))
    d._accept()
    assert s.first_run_done is True
    assert Settings.load().photographer_name == "Vignesh"


def test_project_flow_in_ui(qapp, tmp_path):
    from bcp_studio.core.importer import ImportOptions, run_import, scan
    from bcp_studio.core.projects import create_project
    from tests.helpers import make_card

    w, s = _window(qapp, projects_dir=str(tmp_path / "projects"))
    cat = w.ctx.catalog
    pid = create_project(cat, s.projects_dir, client="Arjun & Meera", shoot_type="Reception", shoot_date="2026-11-21")
    card = make_card(tmp_path / "card", 3)
    run_import(cat, cat.project(pid), scan(card), ImportOptions())
    w.go("dashboard")
    assert w.dashboard.s_projects.value.text() == "1"
    assert w.dashboard.s_photos.value.text() == "3"
    assert len(w.dashboard.project_cards) == 1
    w.go("projects")
    assert len(w.projects_page.rows) == 1
    w.projects_page.search.setText("zzz")
    assert len(w.projects_page.rows) == 0
    w.open_project(pid)
    assert w.current_key() == "project"
    assert w.project_page.model.rowCount() == 3
    assert w.sidebar.items["projects"].isChecked()


def test_new_project_dialog(qapp, tmp_path):
    from bcp_studio.ui.dialogs import NewProjectDialog

    w, s = _window(qapp, projects_dir=str(tmp_path / "p"))
    d = NewProjectDialog(w.ctx)
    d._create()
    assert d.project_id is None  # client required
    d.client.setText("Karthik & Divya")
    d._create()
    p = w.ctx.catalog.project(d.project_id)
    assert p.name == "Karthik & Divya - Wedding"
    assert (tmp_path / "p").exists() and p.originals_dir.is_dir()
