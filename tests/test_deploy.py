"""The job that puts the photographs on the website, as far as it can be tried without GitHub."""

import re
import subprocess
import textwrap
from pathlib import Path

WORKFLOW = (Path(__file__).resolve().parents[1] / ".github/workflows/deploy.yml").read_text()


def git(*arguments, folder):
    me = ("-c", "user.name=test", "-c", "user.email=test@example.org")
    return subprocess.run(["git", "-C", str(folder), *me, *arguments], check=True, capture_output=True, text=True).stdout


def test_the_photographs_come_from_their_branch(tmp_path):
    ours, copy = tmp_path / "ours", tmp_path / "copy"
    for folder, branch, name in ((ours, "main", "README.md"), (ours, "last-night", "phone.jpg")):
        folder.mkdir(exist_ok=True)
        git("init", "-q", "-b", "main", folder=folder)
        git("checkout", "-q", "--orphan", branch, folder=folder)
        git("rm", "-rfq", "--ignore-unmatch", ".", folder=folder)
        (folder / name).write_text(f"the {name} of {branch}")
        git("add", "-A", folder=folder)
        git("commit", "-q", "-m", name, folder=folder)
    # GitHub's checkout has only the last commit of main
    git("clone", "-q", "--depth", "1", "--branch", "main", f"file://{ours}", str(copy), folder=tmp_path)
    steps = re.search(r"- name: Take the photographs.*?run: \|\n(.*?)\n      - ", WORKFLOW, re.S)[1]
    subprocess.run(["bash", "-eo", "pipefail", "-c", textwrap.dedent(steps)], cwd=copy, check=True)
    files = [file for file in (copy / "site").rglob("*") if file.is_file()]
    assert files == [copy / "site" / "last-night" / "phone.jpg"]


def test_nothing_goes_online_from_a_private_repository():
    assert "if: ${{ !github.event.repository.private }}" in WORKFLOW
