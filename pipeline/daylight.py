"""Two daytime pictures of a place: before its light came on, and now.

    python -m pipeline.daylight           for the lights with a proven name, into the website
    python -m pipeline.daylight --look    all bright new lights, to find out what they are

All pictures are made in work/daylight, with a sheet for each light. Those of lights without a name stay
there: nobody has checked yet what stands there. A light that is finished is not asked for again. Delete
its .json file to do so.
"""

import argparse
import io
import json
import sys
from datetime import date
from math import inf
from pathlib import Path
from time import monotonic

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .looks import FIRST, Look, choose
from .nightphoto import FONT
from .osm import room, write
from .paths import site, work
from .pictures import NoAnswer
from .proof import named
from .sentinel import ACROSS, CELL, Square, crop
from .tone import develop

TIMES, BRIGHT = 4, 3  # a new light is this many times as bright as in 2012-14, and has so many nW/cm2/sr
SIZE = ACROSS // CELL  # every cell of the satellite is a pixel
QUALITY = 80  # 57 KB for a picture, on average
SPARE = 0.3  # km between a picture and the closed land beside it, because no map is exact
LEAST = 240  # cells. A smaller picture does not show what came on

# A sheet: before, now, and the middle of now from nearer
SIDE, GAP, FOOT = 450, 8, 36  # pixels
NEAR = 200  # cells of the satellite, 2 km
SHEET_QUALITY = 62


def take(light: dict, folder: Path, *, until: date | None = None, sheet: bool = False) -> dict:
    """Both pictures of a light. The note about them is written last, so a light with a note is finished."""
    square = Square(light["lat"], light["lon"])
    looks = dict(zip(("before", "after"), choose(square, until=until), strict=True))
    grounds = {name: crop(look.scene, square, SIZE)[0] for name, look in looks.items() if look}
    pictures = dict(zip(grounds, develop(list(grounds.values())), strict=True)) if grounds else {}
    note = {key: light[key] for key in ("id", "lat", "lon")} | {"until": until and until.isoformat()}
    note |= {name: look and _about(look) for name, look in looks.items()}
    for name in looks:
        file = folder / f"{light['id']}-{name}.webp"
        if name in pictures:
            _keep(file, pictures[name], QUALITY)
        else:
            file.unlink(missing_ok=True)
    if sheet:
        _keep(folder / f"{light['id']}.webp", _sheet(pictures, note), SHEET_QUALITY)
    write(folder / f"{light['id']}.json", note)
    return note


def publish(light: dict) -> dict:
    """Puts the pictures of a named light into the website, and says what new-lights.json needs to know about them.

    A picture in which the building has begun, or in which the light was already there, is not "before". Where
    villages shone a little all the time, the light that counts came in the three years around `came`.
    """
    lit = light["since"] if isinstance(light["since"], int) else light["came"] - 1
    begun = [light[what] for what in ("building_began", "work_seen") if light.get(what)]
    until = min([date(lit, 1, 1), *map(_first_day, begun)])
    folder, shown = work() / "daylight", site() / "daylight"
    file = folder / f"{light['id']}.json"
    note = json.loads(file.read_text()) if file.exists() else None
    if not note or (until > date(FIRST, 11, 1) and not _from_before(note, until)):
        folder.mkdir(parents=True, exist_ok=True)
        note = take(light, folder, until=until, sheet=True)
    shown.mkdir(parents=True, exist_ok=True)
    side = _side(light)
    day = {"across": side * CELL / 1000}
    for name in ("before", "after"):
        picture = f"{light['id']}-{name}.webp"
        if side and note[name] and (name == "after" or _from_before(note, until)):
            _show(folder / picture, shown / picture, side)
            day[name] = {"file": f"daylight/{picture}", "date": note[name]["date"]}
        else:
            (shown / picture).unlink(missing_ok=True)
    return day


def _side(light: dict) -> int:
    """How many cells the pictures on the website have on each side, without any closed land. 0: it is too near."""
    whole = ACROSS / 2000 + SPARE
    free = room(light["lat"], light["lon"], whole)
    side = SIZE if free == whole else 20 * int(10 * (free - SPARE))
    return side if side >= LEAST else 0


def _show(made: Path, shown: Path, side: int) -> None:
    if side == SIZE:
        return _write(shown, made.read_bytes())
    rim = (SIZE - side) // 2
    with Image.open(made) as picture:
        _keep(shown, np.asarray(picture.convert("RGB"))[rim:-rim, rim:-rim], QUALITY)


def _first_day(moment: str) -> date:
    """Of a year like 2017, a month like 2017-10 or a day."""
    return date.fromisoformat(f"{moment}-01-01"[:10])


def _from_before(note: dict, until: date) -> bool:
    """Whether the picture from before the light is old enough, or it is known that there is none."""
    if note["before"]:
        return note["before"]["date"] < until.isoformat()
    return note["until"] is None or note["until"] >= until.isoformat()


def _about(look: Look) -> dict:
    return {
        "date": look.scene.day.isoformat(),
        "scene": look.scene.id,
        "hidden": round(look.hidden, 4),
        "haze": round(look.haze, 4),
    }


def _keep(file: Path, picture: np.ndarray, quality: int) -> None:
    content = io.BytesIO()
    Image.fromarray(picture).save(content, "WEBP", quality=quality, method=6)
    _write(file, content.getvalue())


def _write(file: Path, content: bytes) -> None:
    """A break leaves the old file or the new one, never half of one."""
    part = file.with_suffix(".part")
    part.write_bytes(content)
    part.replace(file)


def _sheet(pictures: dict[str, np.ndarray], note: dict) -> np.ndarray:
    """The place before and now, and its middle from nearer, with the dates."""
    page = Image.new("RGB", (3 * SIDE + 2 * GAP, SIDE + FOOT))
    pen, font = ImageDraw.Draw(page), ImageFont.truetype(FONT, 22)
    rim = (SIZE - NEAR) // 2
    near = pictures["after"][rim:-rim, rim:-rim] if "after" in pictures else None
    panels = (("before", pictures.get("before"), "5 km"), ("after", pictures.get("after"), "5 km"), ("after", near, "2 km"))
    for number, (name, picture, across) in enumerate(panels):
        left, told = number * (SIDE + GAP), "no clear picture"
        if picture is not None:
            page.paste(Image.fromarray(picture).resize((SIDE, SIDE), Image.LANCZOS), (left, 0))
            day = date.fromisoformat(note[name]["date"])
            told = f"{day.day} {day:%B %Y}, {across} across"
        pen.text((left + 2, SIDE + 5), told, font=font, fill="white")
    pen.text((page.width - 2, SIDE + 5), str(note["id"]), font=font, fill="white", anchor="ra")
    return np.asarray(page)


def credit(notes: list[dict]) -> str:
    """Who has to be named under the pictures. The years are those of the pictures."""
    years = sorted({note[name]["date"][:4] for note in notes for name in ("before", "after") if note.get(name)})
    return f"Daytime pictures: contains modified Copernicus Sentinel data {', '.join(years)}"


def new(lights: list[dict]) -> list[dict]:
    """The lights that came on or grew a lot since 2012-14."""
    return [one for one in lights if one["light"] >= max(TIMES * one["before"], BRIGHT)]


def look_at(lights: list[dict], folder: Path, minutes: float = inf) -> int:
    """Pictures and a sheet for each of these lights, and a list of all dates. How many are not finished.

    After so many minutes no other light is begun.
    """
    folder.mkdir(parents=True, exist_ok=True)
    begun, silent = monotonic(), 0
    for number, light in enumerate(lights, 1):
        if (folder / f"{light['id']}.json").exists():
            continue
        if monotonic() - begun > 60 * minutes:
            silent += 1
            continue
        try:
            note = take(light, folder, sheet=True)
        except NoAnswer as error:
            silent += 1
            print(f"{number} of {len(lights)}: {light['id']} not finished. {error}", flush=True)
            continue
        before, after = (note[name]["date"] if note[name] else "nothing clear" for name in ("before", "after"))
        print(f"{number} of {len(lights)}: {light['id']} before {before}, now {after}", flush=True)
    notes = [json.loads(file.read_text()) for file in sorted(folder.glob("[0-9]*.json"))]
    about = {"made": date.today().isoformat(), "credit": credit(notes), "across": ACROSS / 1000}
    write(folder / "look.json", about | {"lights": notes})
    return silent


def publish_all(lights: list[dict]) -> int:
    silent = 0
    for light in lights:
        try:
            publish(light)
        except NoAnswer as error:
            silent += 1
            print(f"{light['id']} not finished. {error}", flush=True)
    print(f"daytime pictures of {len(lights) - silent} lights with a name")
    return silent


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m pipeline.daylight", description=__doc__.split("\n")[0])
    parser.add_argument("--look", action="store_true", help="all bright new lights, with a sheet for each")
    parser.add_argument("--part", default="1/1", metavar="2/4", help="only every fourth light, beginning with the second")
    parser.add_argument("--minutes", type=float, default=inf, metavar="90", help="begin no other light after this time")
    asked = parser.parse_args(arguments)
    if asked.look:
        part, parts = map(int, asked.part.split("/"))
        lights = new(json.loads((work() / "lights.json").read_text())["lights"])[part - 1 :: parts]
        silent = look_at(lights, work() / "daylight", asked.minutes)
    else:
        silent = publish_all(named()[0])
    if silent:
        print(f"{silent} lights are not finished. Start this again to go on with them")
    return 1 if silent else 0


if __name__ == "__main__":
    sys.exit(main())
