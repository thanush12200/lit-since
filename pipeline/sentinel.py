"""Daytime pictures of a square of ground, from the satellites Sentinel-2.

Microsoft's Planetary Computer finds the scenes and cuts the square out of them. It needs no key. The
square lies on the satellite's own cells of 10 metres, so nothing is stretched or smoothed.
Contains modified Copernicus Sentinel data.
"""

import io
import time
from dataclasses import dataclass
from datetime import date
from math import asinh, atan2, atanh, cos, cosh, radians, sin, sinh, sqrt

import numpy as np
import requests
from PIL import Image

from .near import KM
from .pictures import NoAnswer

SERVER = "https://planetarycomputer.microsoft.com/api"
SCENES = "sentinel-2-l2a"
COLOURS = ("B04", "B03", "B02")  # red, green, blue
KINDS = "SCL"  # what the makers of the data take each cell for: cloud, shadow, water, plants ...

ACROSS = 5000  # metres, the side of a square
CELL = 10
STEP = 20  # one grey step of a crop, in steps of the satellite. 10,000 of these are all the light there is
BESIDE = 0.35  # degrees. So near to the edge of a zone its tiles may end
CLOUD = 60  # percent of a scene. It is 110 km wide, so a square in a cloudy one can be clear


@dataclass(frozen=True)
class Square:
    """A square of ground around a position, with north at the top."""

    lat: float
    lon: float

    @property
    def zones(self) -> tuple[int, ...]:
        """On which flat maps the satellite's cells lie here. Each is for a strip of the Earth, 6 degrees wide.

        Near the edge of a strip its tiles may end before the strip does, and only those of the next one go on.
        """
        strips = (self.lon + 180) / 6
        own = int(strips) + 1
        other = own + (1 if strips % 1 > 0.5 else -1)
        return (own, other) if 6 * abs(strips - round(strips)) < BESIDE else (own,)

    def box(self, zone: int) -> tuple[int, int, int, int]:
        """West, south, east and north edge in metres."""
        x, y = (round(middle / CELL) * CELL for middle in metres(self.lat, self.lon, zone))
        half = ACROSS // 2
        return x - half, y - half, x + half, y + half


@dataclass(frozen=True)
class Scene:
    """What one satellite saw on one day."""

    id: str
    day: date
    zero: int  # the value that stands for no light
    cloud: float  # percent of the whole scene
    zone: int  # on whose flat map its cells lie


def metres(lat: float, lon: float, zone: int) -> tuple[float, float]:
    """East and north on the flat map of a zone (UTM), after Krüger's series of 1912. Exact to a millimetre."""
    flat = 1 / 298.257223563
    n = flat / (2 - flat)
    radius = 6378137 / (1 + n) * (1 + n**2 / 4 + n**4 / 64)
    series = (n / 2 - 2 * n**2 / 3 + 5 * n**3 / 16, 13 * n**2 / 48 - 3 * n**3 / 5, 61 * n**3 / 240)
    bend, away = 2 * sqrt(n) / (1 + n), radians(lon - (zone * 6 - 183))
    t = sinh(asinh(sin(radians(lat)) / cos(radians(lat))) - bend * atanh(bend * sin(radians(lat))))
    up, side = atan2(t, cos(away)), atanh(sin(away) / sqrt(1 + t**2))
    waves = [(2 * j, a) for j, a in enumerate(series, 1)]
    x = side + sum(a * cos(j * up) * sinh(j * side) for j, a in waves)
    y = up + sum(a * sin(j * up) * cosh(j * side) for j, a in waves)
    return 500_000 + 0.9996 * radius * x, 0.9996 * radius * y


def search(square: Square, first: date, last: date, *, session=requests, tries: int = 6, wait: float = 3) -> list[Scene]:
    """The scenes that hold the whole square, one for each day, the oldest first."""
    for zone in square.zones:
        if scenes := _search(square, zone, first, last, session, tries, wait):
            break
    return scenes


def _search(square: Square, zone: int, first: date, last: date, session, tries: int, wait: float) -> list[Scene]:
    up = ACROSS / 2000 / KM
    side = up / cos(radians(square.lat))
    west, east, south, north = square.lon - side, square.lon + side, square.lat - up, square.lat + up
    ring = [[west, south], [east, south], [east, north], [west, north], [west, south]]
    wanted = [
        {"op": "s_contains", "args": [{"property": "geometry"}, {"type": "Polygon", "coordinates": [ring]}]},
        {"op": "=", "args": [{"property": "proj:epsg"}, 32600 + zone]},
        {"op": "<=", "args": [{"property": "eo:cloud_cover"}, CLOUD]},
        {
            "op": "t_intersects",
            "args": [{"property": "datetime"}, {"interval": [f"{first}T00:00:00Z", f"{last}T23:59:59Z"]}],
        },
    ]
    question = {
        "collections": [SCENES],
        "filter-lang": "cql2-json",
        "filter": {"op": "and", "args": wanted},
        "sortby": [{"field": "datetime", "direction": "asc"}],
        "fields": {
            "include": [
                "id",
                "properties.datetime",
                "properties.eo:cloud_cover",
                "properties.s2:processing_baseline",
            ],
            "exclude": ["assets", "links", "geometry", "bbox"],
        },
        "limit": 500,
    }

    def read(reply):
        return [(one["id"], one["properties"]) for one in reply.json()["features"]]

    scenes = {}
    for name, about in _ask("POST", f"{SERVER}/stac/v1/search", read, session, tries, wait, json=question):
        # The makers of the data add 1000 to every value since 2022, in version 4 and later
        zero = 1000 if about["s2:processing_baseline"] >= "04.00" else 0
        day = date.fromisoformat(about["datetime"][:10])
        scenes.setdefault(day, Scene(name, day, zero, about["eo:cloud_cover"], zone))
    return [scenes[day] for day in sorted(scenes)]


def crop(
    scene: Scene, square: Square, size: int, *, session=requests, tries: int = 6, wait: float = 3
) -> tuple[np.ndarray, np.ndarray]:
    """The square, `size` cells wide and high: which share of the light the ground sends back (red, green, blue),
    and what kind of ground or cloud each cell is."""
    map_of_zone = f"EPSG:{32600 + scene.zone}"
    question = [
        ("collection", SCENES),
        ("item", scene.id),
        *(("assets", band) for band in (*COLOURS, KINDS)),
        ("asset_as_band", "true"),
        ("coord_crs", map_of_zone),
        ("dst_crs", map_of_zone),
        *[("rescale", f"{scene.zero},{scene.zero + 255 * STEP}")] * 3,
        ("rescale", "0,255"),
        ("return_mask", "false"),  # so the kinds travel in the place of the mask, and one picture is enough
    ]
    edges = ",".join(map(str, square.box(scene.zone)))

    def read(reply):
        with Image.open(io.BytesIO(reply.content)) as picture:
            cells = np.asarray(picture)
        if cells.shape != (size, size, 4):
            raise OSError(f"asked for {size}x{size}, got {cells.shape}")
        return cells

    address = f"{SERVER}/data/v1/item/bbox/{edges}/{size}x{size}.png"
    cells = _ask("GET", address, read, session, tries, wait, params=question)
    return cells[..., :3].astype(np.float32) * STEP / 10_000, cells[..., 3]


def _ask(method: str, address: str, read, session, tries: int, wait: float, **question):
    """What `read` finds in the answer. A busy server, a cut-off file and a wrong size are asked again.

    An error never tells the address: it holds the position, and most lights have no name yet.
    """
    problem = ""
    for attempt in range(tries):
        if attempt:
            time.sleep(wait * attempt)
        try:
            reply = session.request(method, address, timeout=120, **question)
            if reply.status_code == 200:
                return read(reply)
            problem = f"the server answered {reply.status_code}"
        except requests.RequestException as error:
            problem = type(error).__name__
        except (OSError, SyntaxError, ValueError, KeyError) as error:
            problem = f"{type(error).__name__}: {error}"
    raise NoAnswer(f"Planetary Computer: {problem}")
