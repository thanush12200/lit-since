"""The image of the morning job. Nobody builds it on every change, so its list of files is compared here."""

from pathlib import Path

ROOT = Path(__file__).parents[1]


def test_everything_that_is_copied_into_the_image_is_let_through():
    let_through = {line[1:].strip("/") for line in (ROOT / ".dockerignore").read_text().splitlines() if line[:1] == "!"}
    lines = [line.split()[1:-1] for line in (ROOT / "Dockerfile").read_text().splitlines() if line.startswith("COPY ")]
    copied = {name for names in lines for name in names}
    assert "pipeline" in copied
    assert copied <= let_through
