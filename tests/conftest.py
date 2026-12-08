import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(autouse=True)
def isolated_data(tmp_path, monkeypatch):
    """Every test gets its own app-data folder, so real settings are never touched."""
    from bcp_studio.core import paths

    paths.set_data_dir(tmp_path / "appdata")
    yield tmp_path
    paths.set_data_dir(None)


@pytest.fixture(scope="session")
def qapp():
    from bcp_studio.app import create_app

    return create_app(["test"])
