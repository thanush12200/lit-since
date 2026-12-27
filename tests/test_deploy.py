"""The job that publishes the website, as far as it can be tried without GitHub: its commands run here, with a
stand-in for GitHub's own program `gh`."""

import os
import re
import subprocess
import tarfile
import textwrap
from pathlib import Path

import pytest

WORKFLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"
WORKFLOW = (WORKFLOWS / "deploy.yml").read_text()

GH = """#!/bin/bash
# A release is a folder. `state` in it holds the assets whose upload was not finished.
echo "$*" >>"$GITHUB/asked"
if [ -s "$GITHUB/fails" ]; then
  sed -i.old 1d "$GITHUB/fails"
  echo "HTTP 502" >&2
  exit 1
fi
question=.
for ((n = 1; n <= $#; n++)); do
  case "${!n}" in
    --jq) n=$((n + 1)); question=${!n} ;;
    --pattern) n=$((n + 1)); patterns+=("${!n}") ;;
    --dir) n=$((n + 1)); folder=${!n} ;;
    --*) ;;
    *) words+=("${!n}") ;;
  esac
done
releases() {
  cd "$GITHUB/releases"
  for tag in *; do
    [ -d "$tag" ] || continue
    for name in $(ls -r "$tag"); do # nobody promises an order
      name="$tag/$name"
      state=uploaded
      grep -qsx "${name#*/}" "$GITHUB/half" && state=starter
      echo "{\\"name\\": \\"${name#*/}\\", \\"state\\": \\"$state\\"}"
    done | jq -s "{tag_name: \\"$tag\\", assets: .}"
  done | jq -s .
}
release="$GITHUB/releases/${words[2]}"
case "${words[*]:0:2}" in
  "api repos/{owner}/{repo}/releases") releases | jq -r "$question" ;;
  "release download")
    mkdir -p "${folder:=.}"
    for pattern in "${patterns[@]}"; do cp "$release"/$pattern "$folder" || exit 1; done ;;
  "release upload") cp "${words[@]:3}" "$release" ;;
  "release delete-asset") rm "$release/${words[3]}" ;;
  *) echo "gh $* is not known here" >&2; exit 9 ;;
esac
"""


def git(*arguments, folder):
    me = ("-c", "user.name=test", "-c", "user.email=test@example.org")
    return subprocess.run(["git", "-C", str(folder), *me, *arguments], check=True, capture_output=True, text=True).stdout


def job(name):
    return re.split(r"\n  (?=\S)", WORKFLOW.split(f"\n  {name}:\n")[1])[0]


class Machine:
    """One of GitHub's machines, for the steps of a job that are commands."""

    def __init__(self, folder, monkeypatch):
        self.folder, self.github = folder / "copy", folder / "github"
        self.release = self.github / "releases" / "site-data"
        (self.github / "releases").mkdir(parents=True)
        self.folder.mkdir()
        tools = folder / "tools"
        tools.mkdir()
        for name, text in (("gh", GH), ("sleep", '#!/bin/sh\necho "sleep $*" >>"$GITHUB/asked"\n')):
            (tools / name).write_text(text)
            (tools / name).chmod(0o755)
        monkeypatch.setenv("PATH", f"{tools}:{os.environ['PATH']}")
        monkeypatch.setenv("GITHUB", str(self.github))
        monkeypatch.setenv("GITHUB_OUTPUT", str(self.github / "output"))

    def step(self, title, of):
        """Runs the commands of a step as GitHub does, and says whether they went well."""
        part = re.search(rf"- name: {title}.*?\n        run: \|\n(.*?)(?=\n      - |\n        \w|\Z)", job(of), re.S)[1]
        shell = ["bash", "--noprofile", "--norc", "-eo", "pipefail"] if "shell: bash" in WORKFLOW else ["bash", "-e"]
        done = subprocess.run([*shell, "-c", textwrap.dedent(part)], cwd=self.folder, capture_output=True, text=True)
        print(done.stdout, done.stderr)
        return done.returncode == 0

    def keep(self, *names, content="old"):
        """Puts websites into the release."""
        self.release.mkdir(exist_ok=True)
        for name in names:
            page = self.github / "index.html"
            page.write_text(f"{content} {name}")
            with tarfile.open(self.release / name, "w:gz") as tar:
                tar.add(page, "index.html")

    def fail(self, times):
        (self.github / "fails").write_text("x\n" * times)

    @property
    def output(self):
        file = self.github / "output"
        return dict(line.split("=", 1) for line in file.read_text().splitlines()) if file.exists() else {}

    @property
    def online(self):
        site = self.folder / "site"
        return {str(file.relative_to(site)): file.read_text() for file in site.rglob("*") if file.is_file()}


@pytest.fixture
def machine(tmp_path, monkeypatch):
    return Machine(tmp_path, monkeypatch)


# --- the job that puts a website online


def test_the_newest_website_of_the_release_goes_online(machine):
    machine.keep("website-2026-12-28-0631.tar.gz", "website-2026-12-30-0905.tar.gz", "website-2026-12-30-0104.tar.gz")
    (machine.release / "data-map.tar.gz").write_text("no website")
    assert machine.step("Take the newest website", of="online")
    assert machine.online == {"index.html": "old website-2026-12-30-0905.tar.gz"}


def test_a_website_that_did_not_arrive_completely_is_not_taken(machine):
    machine.keep("website-2026-12-28-0631.tar.gz", "website-2026-12-30-0905.tar.gz")
    (machine.github / "half").write_text("website-2026-12-30-0905.tar.gz\n")
    assert machine.step("Take the newest website", of="online")
    assert machine.online == {"index.html": "old website-2026-12-28-0631.tar.gz"}


@pytest.mark.parametrize("release", ["no release", "a release without a website"])
def test_before_there_is_a_website_the_photographs_go_online_alone(machine, release):
    if release != "no release":
        machine.release.mkdir()
        (machine.release / "data-map.tar.gz").write_text("no website")
    assert machine.step("Take the newest website", of="online")
    assert machine.online == {}


def test_a_bad_minute_of_github_does_not_cost_the_photograph(machine):
    machine.keep("website-2026-12-28-0631.tar.gz")
    machine.fail(2)
    assert machine.step("Take the newest website", of="online")
    assert machine.online == {"index.html": "old website-2026-12-28-0631.tar.gz"}


def test_without_an_answer_nothing_goes_online(machine):
    """Photographs alone would take the website away."""
    machine.keep("website-2026-12-28-0631.tar.gz")
    machine.fail(99)
    assert not machine.step("Take the newest website", of="online")


def test_a_broken_archive_does_not_go_online(machine):
    machine.keep("website-2026-12-28-0631.tar.gz")
    file = machine.release / "website-2026-12-28-0631.tar.gz"
    file.write_bytes(file.read_bytes()[:-20])
    assert not machine.step("Take the newest website", of="online")


@pytest.mark.parametrize(("of", "folder"), [("online", "site"), ("build", "web/dist")])
def test_the_photographs_come_from_their_branch(tmp_path, monkeypatch, of, folder):
    ours = tmp_path / "ours"
    for branch, name in (("main", "README.md"), ("last-night", "phone.jpg")):
        ours.mkdir(exist_ok=True)
        git("init", "-q", "-b", "main", folder=ours)
        git("checkout", "-q", "--orphan", branch, folder=ours)
        git("rm", "-rfq", "--ignore-unmatch", ".", folder=ours)
        (ours / name).write_text(f"the {name} of {branch}")
        git("add", "-A", folder=ours)
        git("commit", "-q", "-m", name, folder=ours)
    machine = Machine(tmp_path, monkeypatch)
    # GitHub's checkout has only the last commit of main
    git("clone", "-q", "--depth", "1", "--branch", "main", f"file://{ours}", str(machine.folder), folder=tmp_path)
    page = machine.folder / folder / "last-night"
    page.mkdir(parents=True)
    (page / "index.html").write_text("the page around them")
    (page / "phone.jpg").write_text("the one of yesterday")
    assert machine.step("Take the photographs", of=of)
    assert {file.name: file.read_text() for file in page.iterdir()} == {
        "index.html": "the page around them",
        "phone.jpg": "the phone.jpg of last-night",
    }


# --- the job that builds a website


def test_the_data_come_from_the_release(machine):
    machine.keep("website-2026-12-28-0631.tar.gz")
    for name in ("site-data.json", "data-map.tar.gz", "data-names.tar.gz"):
        (machine.release / name).write_text(name)
    assert machine.step("Load the data", of="build")
    assert {file.name for file in (machine.folder / "archives").iterdir()} == {
        "site-data.json",
        "data-map.tar.gz",
        "data-names.tar.gz",
    }
    assert machine.output == {"there": "true"}


def test_without_the_release_there_is_nothing_to_build_and_nothing_fails(machine):
    assert machine.step("Load the data", of="build")
    assert machine.output == {"there": "false"}
    steps = re.split(r"\n      - ", job("build").split("Load the data")[1])[1:]
    assert len(steps) > 4
    for step in steps:
        assert "if: steps.data.outputs.there == 'true'" in step


def test_without_an_answer_nobody_says_that_there_is_no_release(machine):
    machine.fail(99)
    assert not machine.step("Load the data", of="build")
    assert machine.output == {}


def test_the_website_is_kept_and_only_the_oldest_ones_go(machine):
    machine.keep(*(f"website-2026-11-{day}-0631.tar.gz" for day in (10, 11, 12, 13)))
    (machine.release / "data-map.tar.gz").write_text("no website")
    (machine.folder / "web/dist/assets").mkdir(parents=True)
    (machine.folder / "web/dist/index.html").write_text("new")
    assert machine.step("Keep the website", of="build")
    there = sorted(file.name for file in machine.release.iterdir())
    assert there[0] == "data-map.tar.gz"
    assert there[1:3] == ["website-2026-11-12-0631.tar.gz", "website-2026-11-13-0631.tar.gz"]
    assert machine.output == {"website": there[3]}
    assert len(there) == 4
    assert machine.step("Take the newest website", of="online")
    assert machine.online == {"index.html": "new"}


def test_a_website_is_kept_only_after_the_check():
    steps = re.split(r"\n      - ", job("build"))
    check = steps.index("run: python -m pipeline.publish check web/dist\n        if: steps.data.outputs.there == 'true'")
    keep = next(n for n, step in enumerate(steps) if "gh release upload" in step)
    assert check < keep
    assert "continue-on-error" not in job("build")


# --- when which job runs


def test_the_photographs_go_online_when_the_other_job_was_left_out_or_failed():
    """Without a word about the state of the run, GitHub leaves a job out when the one before it was left out."""
    assert re.search(r"^    if: \$\{\{ !cancelled\(\) && ", job("online"), re.M)


def test_a_run_that_waits_is_not_cancelled():
    """GitHub would keep only the newest one, and send a mail for each of the others."""
    assert re.search(r"\nconcurrency:\n  group: website\n  queue: max\n", WORKFLOW)


def test_pages_gets_a_second_chance():
    first, second = re.findall(r"- uses: actions/deploy-pages@v\d\n(.*?)(?=\n      - |\Z)", job("online"), re.S)
    assert "id: first\n        continue-on-error: true" in first
    assert "if: steps.first.outcome == 'failure'" in second  # the conclusion of the first one is always "success"


def test_the_photographs_of_last_night_replace_those_that_were_kept_with_the_website():
    steps = [re.search(rf"- name: Take the {what}", job("online")).start() for what in ("newest website", "photographs")]
    assert steps == sorted(steps)


def test_nothing_goes_online_from_a_private_repository():
    jobs = re.findall(r"^  (\w+):$", WORKFLOW.split("\njobs:\n")[1], re.M)
    assert jobs == ["build", "online"]
    for name in jobs:
        condition = re.search(r"^    if: \$\{\{ (.*) \}\}$", job(name), re.M)[1]
        assert re.match(r"(!cancelled\(\) && )?!github\.event\.repository\.private && ", condition)


@pytest.mark.parametrize(
    ("event", "photograph", "built", "website", "runs"),
    [
        ("workflow_dispatch", True, "skipped", "", True),  # every morning
        ("workflow_dispatch", False, "success", "website-1", True),
        ("workflow_dispatch", False, "failure", "", False),  # what is online stays
        ("workflow_dispatch", False, "success", "", True),  # no release yet: the photographs alone
        ("push", None, "success", "website-1", True),
        ("push", None, "failure", "", False),
        ("push", None, "success", "", False),  # the first push into a new repository: there is nothing at all
    ],
)
def test_when_something_goes_online(event, photograph, built, website, runs):
    condition = re.search(r"^    if: \$\{\{ (.*) \}\}$", job("online"), re.M)[1]
    values = {
        "!cancelled()": True,
        "!github.event.repository.private": True,
        "github.event_name": event,
        "inputs.photograph": photograph,
        "needs.build.result": built,
        "needs.build.outputs.website": website,
    }
    for name, value in values.items():
        condition = condition.replace(name, repr(value))
    assert bool(eval(condition.replace("&&", " and ").replace("||", " or "))) == runs


def test_npm_never_sees_the_key_to_the_repository():
    """It runs programs of others."""
    assert "persist-credentials: false" in job("build")
    for step in re.split(r"\n      - ", job("build")):
        assert not ("npm" in step and "GH_TOKEN" in step)


def test_the_lists_that_are_never_published_are_not_asked_for():
    assert "lights.json" not in WORKFLOW
    assert "history" not in WORKFLOW
