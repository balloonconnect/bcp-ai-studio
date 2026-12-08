import json

from bcp_studio.core import paths
from bcp_studio.core.settings import Settings


def test_defaults_when_missing():
    s = Settings.load()
    assert s.first_run_done is False
    assert s.studio_name == "Balloon Connect Photography"


def test_round_trip():
    s = Settings(photographer_name="Vignesh Kannan", first_run_done=True)
    s.save()
    t = Settings.load()
    assert t.photographer_name == "Vignesh Kannan"
    assert t.first_run_done is True
    assert t.initials == "VK"
    assert t.first_name == "Vignesh"


def test_unknown_keys_are_kept():
    paths.settings_file().write_text(json.dumps({"studio_name": "X", "future_flag": 3}))
    s = Settings.load()
    assert s.studio_name == "X"
    assert s.extra["future_flag"] == 3
    s.save()
    assert json.loads(paths.settings_file().read_text())["extra"]["future_flag"] == 3


def test_broken_file_is_backed_up_not_fatal():
    paths.settings_file().write_text("{not json")
    s = Settings.load()
    assert s.first_run_done is False
    assert paths.settings_file().with_suffix(".broken.json").exists()


def test_initials_fallback():
    assert Settings(photographer_name="").initials == "B"
    assert Settings(photographer_name="Aswini").initials == "A"
