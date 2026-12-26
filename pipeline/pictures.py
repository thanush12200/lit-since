"""NASA's night pictures of the Earth, turned into real light.

The pictures are grey. Each grey step stands for a range of light, and NASA publishes the table.
Two values are special: 0 means that there is no data, and 255 means "38.2 or more".
Steps of grey are not steps of light, so nothing may be averaged or compared before `light`.
"""

import fcntl
import io
import json
import os
import tempfile
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
import requests
from PIL import Image

SERVER = "https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi"
CORRECTED = "VIIRS_{}_GapFilled_BRDF_Corrected_DayNightBand_Radiance"

# First and last night with a corrected picture of India. None: the satellite is still working.
SATELLITES: dict[str, tuple[date, date | None]] = {
    "SNPP": (date(2012, 1, 19), date(2026, 11, 1)),
    "NOAA20": (date(2018, 1, 5), None),
    "NOAA21": (date(2026, 10, 27), None),
}

CELL = 9 / 2048  # degrees, about 480 metres: the size of a cell in NASA's own pictures

_TABLE = json.loads(Path(__file__).with_name("grey_to_light.json").read_text())["steps"]
_GREYS = np.array([grey for grey, _ in _TABLE], np.uint8)
_STARTS = np.array([start for _, start in _TABLE], np.float32)
CAP = float(_STARTS[-1])
_LIGHT = np.full(256, np.nan, np.float32)
_LIGHT[_GREYS] = np.append((_STARTS[:-1] + _STARTS[1:]) / 2, _STARTS[-1])

Image.MAX_IMAGE_PIXELS = None  # all of India is 55 million cells


class NoPicture(Exception):
    """NASA has no usable picture for this night."""


@dataclass(frozen=True)
class Window:
    """A rectangle of NASA's cells, counted from 180 W and 90 N."""

    column: int
    row: int
    width: int
    height: int

    @property
    def west(self) -> float:
        return self.column * CELL - 180

    @property
    def north(self) -> float:
        return 90 - self.row * CELL

    @property
    def east(self) -> float:
        return self.west + self.width * CELL

    @property
    def south(self) -> float:
        return self.north - self.height * CELL

    @classmethod
    def around(cls, lat: float, lon: float, reach: int) -> "Window":
        """The cell of a place, with `reach` more cells on every side."""
        column, row = int((lon + 180) // CELL), int((90 - lat) // CELL)
        return cls(column - reach, row - reach, 2 * reach + 1, 2 * reach + 1)

    def cell(self, lat: float, lon: float) -> tuple[int, int]:
        """Column and row of a place inside this window."""
        return int((lon + 180) // CELL) - self.column, int((90 - lat) // CELL) - self.row

    def place(self, x: float, y: float) -> tuple[float, float]:
        """Latitude and longitude of the middle of a cell."""
        return self.north - (y + 0.5) * CELL, self.west + (x + 0.5) * CELL


# 67.5 to 99 E, 4.5 to 38.25 N: NASA gives it in one picture of about 25 MB
INDIA = Window(56320, 11776, 7168, 7680)


def light(grey) -> np.ndarray:
    """Light in nW/cm2/sr. No data becomes nan."""
    return _LIGHT[np.asarray(grey, np.uint8)]


def to_grey(value) -> np.ndarray:
    """The grey step that holds this much light, to store results the way NASA does."""
    value = np.asarray(value, np.float32)
    step = np.searchsorted(_STARTS, np.nan_to_num(value), side="right") - 1
    return np.where(np.isnan(value), 0, _GREYS[np.clip(step, 0, len(_GREYS) - 1)]).astype(np.uint8)


def fetch(
    satellite: str,
    night: date,
    window: Window = INDIA,
    *,
    layer: str = CORRECTED,
    session=None,
    folder: Path | None = None,
    tries: int = 4,
    wait: float = 3,
) -> np.ndarray:
    """One night as grey steps. Raises NoPicture when there is nothing to see in it."""
    if satellite not in SATELLITES:
        raise ValueError(f"unknown satellite {satellite}")
    first, last = SATELLITES[satellite]
    if night < first or (last and night > last):
        raise NoPicture(f"{satellite} has no picture of {night}")

    kept = None
    name = layer.format(satellite)
    if folder:
        size = f"{window.column}-{window.row}-{window.width}x{window.height}"
        kept = Path(folder) / f"{name}_{night}_{size}.png"
        if kept.exists():
            return _read(kept.read_bytes())

    ask = {
        "SERVICE": "WMS",
        "REQUEST": "GetMap",
        "VERSION": "1.1.1",
        "LAYERS": name,
        "SRS": "EPSG:4326",
        "BBOX": f"{window.west!r},{window.south!r},{window.east!r},{window.north!r}",
        "WIDTH": window.width,
        "HEIGHT": window.height,
        "FORMAT": "image/png",
        "TIME": night.isoformat(),
    }
    problem = ""
    for attempt in range(tries):
        if attempt:
            time.sleep(wait * attempt)
        try:
            with _turn():
                reply = (session or requests).get(SERVER, params=ask, timeout=120)
            if reply.status_code != 200:
                problem = f"the server answered {reply.status_code}"
                continue
            grey = _read(reply.content)
        except (requests.RequestException, OSError, SyntaxError) as error:
            problem = f"{type(error).__name__}: {error}"
            continue
        if grey.shape != (window.height, window.width):
            problem = f"asked for {window.width}x{window.height}, got {grey.shape[1]}x{grey.shape[0]}"
            continue
        if not grey.any():
            raise NoPicture(f"{name} is empty on {night}")
        if kept:
            kept.parent.mkdir(parents=True, exist_ok=True)
            part = kept.with_suffix(f".{os.getpid()}.part")
            part.write_bytes(reply.content)
            part.replace(kept)
        return grey
    raise NoPicture(f"{name} on {night}: {problem}")


@contextmanager
def _turn(places: int = 3):
    """NASA asks everyone to stay under 50 Mbit/s: three downloads at a time on this computer."""
    while True:
        for place in range(places):
            with open(Path(tempfile.gettempdir()) / f"lit-since-download-{place}", "w") as door:
                try:
                    fcntl.flock(door, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    continue
                yield
                return
        time.sleep(0.05)


def _read(content: bytes) -> np.ndarray:
    with Image.open(io.BytesIO(content)) as picture:
        return np.asarray(picture.convert("RGBA"))[..., 0].copy()


def fresh(grey: np.ndarray, earlier: list[np.ndarray]) -> np.ndarray:
    """Which cells were really seen, and are not an old value that NASA repeats under clouds.

    A real look changes the noise in almost every cell. A cell is fresh when it or a direct
    neighbour differs from each of the earlier pictures.
    """
    seen = grey != 0
    for old in earlier:
        seen &= _spread(grey != old)
    return seen


def _spread(mask: np.ndarray) -> np.ndarray:
    wide = mask.copy()
    wide[:, 1:] |= mask[:, :-1]
    wide[:, :-1] |= mask[:, 1:]
    both = wide.copy()
    both[1:] |= wide[:-1]
    both[:-1] |= wide[1:]
    return both
