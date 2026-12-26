"""Where the pipeline keeps its files.

work() holds NASA's pictures and everything in between. site() holds what the website loads.
Neither is in git. LIT_WORK and LIT_SITE move them, so that several copies can share one download.
"""

import os
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]


def work() -> Path:
    return Path(os.environ.get("LIT_WORK") or _ROOT / "work")


def site() -> Path:
    return Path(os.environ.get("LIT_SITE") or _ROOT / "web" / "public" / "data")
