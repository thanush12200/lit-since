"""What the workflows on GitHub have to keep to."""

import re
from pathlib import Path

WORKFLOWS = Path(__file__).parents[1] / ".github" / "workflows"


def jobs(workflow: str) -> dict[str, str]:
    parts = re.split(r"^  ([\w-]+):\n", workflow.split("\njobs:\n")[1], flags=re.MULTILINE)
    return dict(zip(parts[1::2], parts[2::2], strict=True))


def test_a_machine_hands_over_only_the_answers_of_its_own_round():
    """An older file that it found in the repository could replace the new one of another machine."""
    handed = jobs((WORKFLOWS / "agent.yml").read_text())["round"].split("upload-artifact")[1]
    answers = [line.strip() for line in handed.splitlines() if "agent/results" in line]
    assert answers == ["agent/results/${{ inputs.part }}/agent-${{ matrix.round }}.jsonl"]


def test_the_list_of_lights_is_only_used_in_a_private_repository():
    """One of them could be a place that must not be shown, and in a public repository everybody can load
    the artifacts and the release."""
    files = {file.name: file.read_text() for file in WORKFLOWS.glob("*.yml")}
    used = {name: jobs(text) for name, text in files.items() if "lights.json" in text}
    assert {"daylight.yml", "history.yml"} <= set(used)
    for name, parts in used.items():
        for job, text in parts.items():
            assert re.search(r"^    if: .*github\.event\.repository\.private\b", text, re.MULTILINE), f"{name}: {job}"
