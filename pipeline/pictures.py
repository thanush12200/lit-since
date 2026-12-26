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
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import requests
from PIL import Image

SERVER = "https://gibs.earthdata.nasa.gov/wms/{}/best/wms.cgi"
CORRECTED = "VIIRS_{}_GapFilled_BRDF_Corrected_DayNightBand_Radiance"

# First and last night with a corrected picture of India. None: the satellite is still working.
SATELLITES: dict[str, tuple[date, date | None]] = {
    "SNPP": (date(2012, 1, 19), date(2026, 11, 1)),
    "NOAA20": (date(2018, 1, 5), None),
    "NOAA21": (date(2026, 10, 27), None),
}

CELL = 9 / 2048  # degrees, about 480 metres: the size of a cell in NASA's own pictures

SETTLED = timedelta(7)  # a gap in a younger picture may still be filled: NASA needs about two days

_TABLE = json.loads(Path(__file__).with_name("grey_to_light.json").read_text())["steps"]
_GREYS = np.array([grey for grey, _ in _TABLE], np.uint8)
_STARTS = np.array([start for _, start in _TABLE], np.float32)
CAP = float(_STARTS[-1])
_LIGHT = np.full(256, np.nan, np.float32)
_LIGHT[_GREYS] = np.append((_STARTS[:-1] + _STARTS[1:]) / 2, _STARTS[-1])

Image.MAX_IMAGE_PIXELS = None  # all of India is 55 million cells


class NoPicture(Exception):
    """NASA has no usable picture for this night."""


class NoAnswer(NoPicture):
    """The server did not send the picture. Unlike an empty one it may exist, and a later try may get it."""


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

    name = layer.format(satellite)
    kept = None
    if folder:
        size = f"{window.column}-{window.row}-{window.width}x{window.height}"
        kept = Path(folder) / f"{name}_{night}_{size}.png"
    box = (window.west, window.south, window.east, window.north)
    grey = ask(name, night, box, (window.width, window.height), session=session, kept=kept, tries=tries, wait=wait)[
        ..., 0
    ].copy()
    if not grey.any():
        raise NoPicture(f"{name} is empty on {night}")
    return grey


def ask(
    layer: str,
    night: date,
    box: tuple[float, float, float, float],
    size: tuple[int, int],
    *,
    srs: str = "EPSG:4326",
    session=None,
    kept: Path | None = None,
    tries: int = 4,
    wait: float = 3,
) -> np.ndarray:
    """Any layer of NASA's map server as red, green, blue and alpha. Alpha is 0 where there is no data.

    `box` is west, south, east, north, and `size` is width, height. With `kept`, the file is saved
    there and used the next time, unless it has gaps and the night is so young that NASA may still
    fill them. A picture without any data is an answer too: look at alpha.
    """
    if kept and kept.exists():
        try:
            return _read(kept.read_bytes())
        except (OSError, SyntaxError):  # damaged, so it is fetched again
            kept.unlink()
    question = {
        "SERVICE": "WMS",
        "REQUEST": "GetMap",
        "VERSION": "1.1.1",
        "LAYERS": layer,
        "SRS": srs,
        "BBOX": ",".join(repr(edge) for edge in box),
        "WIDTH": size[0],
        "HEIGHT": size[1],
        "FORMAT": "image/png",
        "TRANSPARENT": "TRUE",
        "TIME": night.isoformat(),
    }
    problem = ""
    for attempt in range(tries):
        if attempt:
            time.sleep(wait * attempt)
        try:
            with _turn():
                reply = (session or requests).get(SERVER.format(srs.lower().replace(":", "")), params=question, timeout=120)
            if reply.status_code != 200:
                problem = f"the server answered {reply.status_code}"
                continue
            picture = _read(reply.content)
        except (requests.RequestException, OSError, SyntaxError) as error:
            problem = f"{type(error).__name__}: {error}"
            continue
        if picture.shape[:2] != (size[1], size[0]):
            problem = f"asked for {size[0]}x{size[1]}, got {picture.shape[1]}x{picture.shape[0]}"
            continue
        if kept and (picture[..., 3].all() or date.today() - night > SETTLED):
            kept.parent.mkdir(parents=True, exist_ok=True)
            part = kept.with_suffix(f".{os.getpid()}.part")
            part.write_bytes(reply.content)
            part.replace(kept)
        return picture
    raise NoAnswer(f"{layer} on {night}: {problem}")


@contextmanager
def _turn():
    """NASA asks everyone to stay under 50 Mbit/s: three downloads at a time on this computer.

    LIT_DOWNLOADS changes the number, for example to 1 when several machines share the work.
    """
    places = int(os.environ.get("LIT_DOWNLOADS") or 3)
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


def _read(content: bytes, rows: int = 256) -> np.ndarray:
    """In strips. All of India is 220 MB, and the short way holds it three times."""
    with Image.open(io.BytesIO(content)) as picture:
        colours = picture if picture.mode == "RGBA" else picture.convert("RGBA")
        result = np.empty((colours.height, colours.width, 4), np.uint8)
        for top in range(0, colours.height, rows):
            bottom = min(top + rows, colours.height)
            result[top:bottom] = np.asarray(colours.crop((0, top, colours.width, bottom)))
        return result


def fresh(grey: np.ndarray, earlier: list[np.ndarray]) -> np.ndarray:
    """Which cells do not only repeat one of the earlier pictures.

    A real look changes the noise in almost every cell. A cell is fresh when it or a direct
    neighbour differs from each of the earlier pictures.

    Fresh does not prove that the ground was seen. Under clouds NASA shows a typical value of the place,
    which moves a little from time to time. See "Clouds" in docs/measurements.md.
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
