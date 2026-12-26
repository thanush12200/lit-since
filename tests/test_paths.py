from pathlib import Path

from pipeline import paths


def test_folders_are_inside_the_project_unless_told_otherwise(monkeypatch):
    monkeypatch.delenv("LIT_WORK", raising=False)
    monkeypatch.delenv("LIT_SITE", raising=False)
    root = Path(paths.__file__).resolve().parents[1]
    assert paths.work() == root / "work"
    assert paths.site() == root / "web" / "public" / "data"


def test_folders_can_be_shared_between_copies_of_the_project(monkeypatch, tmp_path):
    monkeypatch.setenv("LIT_WORK", str(tmp_path / "w"))
    monkeypatch.setenv("LIT_SITE", str(tmp_path / "s"))
    assert paths.work() == tmp_path / "w"
    assert paths.site() == tmp_path / "s"
