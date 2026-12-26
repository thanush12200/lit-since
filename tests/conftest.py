import tempfile

import pytest


@pytest.fixture(autouse=True)
def own_download_places(request, tmp_path, monkeypatch):
    """The tests must not wait for real downloads on this computer, nor hold them up."""
    if "network" not in request.keywords:
        monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
