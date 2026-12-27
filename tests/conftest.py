import tempfile

import pytest


@pytest.fixture(autouse=True)
def own_download_places(request, tmp_path, monkeypatch):
    """The tests must not wait for real downloads on this computer, nor hold them up."""
    if "network" not in request.keywords:
        monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))


@pytest.fixture
def atlas(tmp_path):
    """Makes the file in which the agent's tools look things up, from invented rows."""
    from agent.atlas import Atlas, build

    def make(**rows):
        build(tmp_path / "atlas.db", **rows)
        return Atlas(tmp_path / "atlas.db")

    return make
