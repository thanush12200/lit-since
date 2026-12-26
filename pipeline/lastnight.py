"""Last night's photograph of India, for the lock screens of a phone and of a computer.

    python -m pipeline.lastnight [--night 2026-12-25]

Two satellites pass over India between midnight and three in the morning, and their first pictures are
on NASA's server before sunrise. This turns them into two photographs, a small copy for the website
and a file with the facts. If the pictures are not there yet, the old files stay and the exit code is 3.
"""

import argparse
import io
import json
import os
import sys
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import numpy as np
from PIL import Image, ImageFile

from pipeline import nightphoto
from pipeline.nights import INDIA_TIME, moonless, moonlight, morning_of, seen_at
from pipeline.passes import away_from_seam, trust
from pipeline.paths import site, work
from pipeline.pictures import CORRECTED, SATELLITES, NoPicture, ask, light

QUICK = "VIIRS_{}_DayNightBand"
REAL = "VIIRS_{}_DayNightBand_At_Sensor_Radiance"
HEAT = "VIIRS_{}_Brightness_Temp_BandI5_Night"
MASK = "VIIRS_{}_Clear_Sky_Confidence_Night"
CLOUD_WATCHER = "NOAA20"  # NOAA-21 has no cloud mask on the server
CLEAR, CLOUDY = 28, 86  # green of the mask: surely clear below, probably cloudy above

FULL = 0.99  # a picture with fewer filled cells is still on its way
OLD_PICTURE = 3  # exit code: at least one file is still from an earlier night
LARGEST = 900_000  # bytes of a photograph
SMALL = 780  # width of the copy for the website
KEEP = timedelta(days=3)

# America is photographed about twelve hours before India on the same date, so its real light is
# always ready. There the rule of the night is read: which grey stands for how much light.
AMERICA, SAMPLE = (-125, -35, -65, 45), (600, 800)


@dataclass(frozen=True)
class Frame:
    """What one screen shows. The box is west, south, east, north in metres of the web map (EPSG:3857)."""

    name: str
    box: tuple[float, float, float, float]
    width: int
    height: int
    date: tuple[int, int]  # column and row where the date is written, over the sea west of Kerala
    text: int  # height of its letters
    clock: tuple[int, int] | None = None  # the picture is darker above these rows

    @property
    def bright(self) -> float:
        """The upper share of the frame that is north of 50 N. In June it is never dark there, and NASA shows nothing."""
        _, south, _, north = self.box
        return max(0.0, (north - 6378137 * np.arcsinh(np.tan(np.radians(50)))) / (north - south))

    def places(self) -> tuple[np.ndarray, np.ndarray]:
        """Latitude of every row and longitude of every column."""
        west, south, east, north = self.box
        y = north - (np.arange(self.height)[:, None] + 0.5) * (north - south) / self.height
        x = west + (np.arange(self.width)[None] + 0.5) * (east - west) / self.width
        return np.degrees(2 * np.arctan(np.exp(y / 6378137)) - np.pi / 2), np.degrees(x / 6378137)


PHONE = Frame("phone", (7458406, -251922, 10964970, 7336642), 1170, 2532, date=(70, 2165), text=30, clock=(700, 1000))
MAC = Frame("mac", (5693285, 489271, 12730090, 4887274), 2560, 1600, date=(480, 1395), text=28)
FRAMES = (PHONE, MAC)


def last_night(now: datetime) -> date:
    """The night that ended this morning in India, named after its evening."""
    return (now.astimezone(UTC) + INDIA_TIME).date() - timedelta(1)


# --- downloads


def download(layer: str, night: date, frame: Frame, larger: int = 1, colour: int = 0) -> np.ndarray:
    """One colour of a layer and its alpha, which is 0 without data. The other colours are only for the eye."""
    size = (larger * frame.width, larger * frame.height)
    return _download(layer, night, frame.box, size, "EPSG:3857", frame.name, frame.bright)[..., [colour, 3]]


def _download(layer, night, box, size, srs, place, bright=0.0) -> np.ndarray:
    """Red, green, blue and alpha of a layer. Only a complete picture is kept for the next run."""
    kept = work() / "lastnight" / f"{layer}_{night}_{place}-{size[0]}x{size[1]}.png"
    picture = ask(layer, night, box, size, srs=srs, kept=kept, tries=3, wait=2)
    if filled(picture, bright) < FULL:
        kept.unlink(missing_ok=True)
    return picture


def filled(picture: np.ndarray, bright: float = 0.0) -> float:
    """The share of cells with data. The upper part that may be too `bright` in June does not count."""
    return float((picture[round(bright * len(picture)) :, :, -1] > 0).mean())


def rule_of_greys(night: date) -> np.ndarray:
    """The light behind each grey of this night. It changes slowly, so the night before is a fair second choice."""
    for day in (night, night - timedelta(1)):
        for satellite in ("NOAA20", "NOAA21"):
            try:
                quick, real = (
                    _download(layer.format(satellite), day, AMERICA, SAMPLE, "EPSG:4326", "america")
                    for layer in (QUICK, REAL)
                )
                both = (quick[..., 3] > 0) & (real[..., 0] > 0)
                return nightphoto.light_scale(quick[both][:, 0], light(real[both][:, 0]))
            except (NoPicture, ValueError):
                continue
    raise NoPicture("the light behind the greys cannot be read")


def known_lights(night: date) -> tuple[str, date]:
    """Layer and night of the newest complete picture in which NASA removed clouds and moonlight."""
    for days in range(2, 30):
        day = night - timedelta(days)
        if moonless(day):
            for satellite in ("NOAA20", "NOAA21"):
                layer = CORRECTED.format(satellite)
                with suppress(NoPicture):
                    if all(filled(_glance(layer, day, frame)) >= FULL for frame in FRAMES):
                        return layer, day
    raise NoPicture("there is no map of the known lights")


def _glance(layer: str, night: date, frame: Frame) -> np.ndarray:
    """A very small copy of a picture, to see whether it is complete."""
    return _download(layer, night, frame.box, (frame.width // 10, frame.height // 10), "EPSG:3857", frame.name)


# --- one photograph


def photograph(
    frame: Frame,
    night: date,
    rule: np.ndarray,
    seen: dict[str, np.ndarray],
    known: np.ndarray,
    heat: dict[str, np.ndarray],
    ground: np.ndarray | None,
) -> np.ndarray:
    """Put together what one or two satellites saw.

    `seen` is their light and `heat` their kelvin, nan where nothing has arrived yet. `ground` is how
    warm the ground is. Heat and ground are only needed when the moon does not show the clouds.
    """
    away = [away_from_seam(satellite, night, *frame.places()) for satellite in seen]
    twice = ~np.isnan(sum(seen.values()))  # both satellites were here
    seen = _complete(list(seen.values()))
    known = nightphoto.without_shine(known)
    parts = [nightphoto.towns(light_seen, known) for light_seen in seen]
    lamps = parts[0][0]
    if len(parts) == 2:
        # A cloud may hide a town from one satellite and not from the other, 50 minutes later.
        lamps = np.maximum(*(part[0] * np.clip(5 * trust(far), 0, 1) for part, far in zip(parts, away, strict=True)))
    rest = _mix([part[1] for part in parts], away)
    del parts

    moonlit = nightphoto.moonlit(rule)
    clouds = np.zeros_like(rest)
    if moonlit > 0:
        clouds += moonlit * 0.55 * nightphoto.clouds_by_moon(rest, known, float(rule[128]))
    if moonlit < 1 and len(seen) == 2:
        lamps = np.maximum(lamps, (1 - moonlit) * twice * nightphoto.unknown_lights(*seen, known))
    if moonlit < 1 and heat and ground is not None:
        away = [away_from_seam(satellite, night, *frame.places()) for satellite in heat]
        kelvins = _mix(_complete(list(heat.values()), ground), away)
        clouds += (1 - moonlit) * 0.40 * nightphoto.clouds_by_heat(kelvins, ground)
    picture = nightphoto.develop(clouds, lamps, frame.clock)
    return nightphoto.stamp(picture, nightphoto.two_lines(night), frame.date, frame.text)


def _complete(values: list[np.ndarray], otherwise: np.ndarray | None = None) -> list[np.ndarray]:
    """Where a satellite has sent nothing, take the other one. Then `otherwise`, or what is around."""
    complete = []
    for value, other in zip(values, reversed(values), strict=True):
        value = np.where(np.isnan(value), other, value)
        missing = np.isnan(value)
        if missing.any():
            rest = nightphoto.typical(np.nan_to_num(value), ~missing, 8) if otherwise is None else otherwise
            value = np.where(missing, rest, value)
        complete.append(value)
    return complete


def _mix(values: list[np.ndarray], away: list[np.ndarray]) -> np.ndarray:
    """One scene without the seams of either satellite.

    Clouds are those of the first satellite, and of the second one at the seam of the first. A mean would
    blur them, because they moved in 50 minutes. But the brightness of wide areas, such as the shine of the
    moon on the sea, changes slowly from one satellite to the other.
    """
    if len(values) == 1:
        return values[0]
    share, sharp = away[0] / (away[0] + away[1] + 1e-3), trust(away[0])
    wide = [np.maximum(nightphoto.blur(value, 60), 0.05) for value in values]
    detail = sharp * (values[0] / wide[0]) + (1 - sharp) * (values[1] / wide[1])
    return (share * wide[0] + (1 - share) * wide[1]) * detail


# --- the whole night


def make(night: date) -> tuple[dict[str, bytes], list[str]]:
    """The files of a night by name, and what is still missing."""
    pair = satellites(night)
    files, facts, missing = {}, {}, []
    with ThreadPoolExecutor(3) as lanes:

        def later(layer: str, day: date, frame: Frame, **how) -> Future:
            return lanes.submit(download, layer, day, frame, **how)

        rule, known = lanes.submit(rule_of_greys, night), lanes.submit(known_lights, night)
        quick = {frame: {name: later(QUICK.format(name), night, frame, larger=2) for name in pair} for frame in FRAMES}
        mask = {frame: later(MASK.format(CLOUD_WATCHER), night, frame, colour=1) for frame in FRAMES}
        rule, (layer, known_night) = rule.result(), known.result()
        known = {frame: later(layer, known_night, frame, larger=2) for frame in FRAMES}
        dark = nightphoto.moonlit(rule) < 1  # only then is the heat needed to find the clouds
        heat = {frame: {name: later(HEAT.format(name), night, frame) for name in pair if dark} for frame in FRAMES}

        for frame in FRAMES:
            # pop: the pictures of one frame make room for those of the next one
            asked = (pictures.pop(frame) for pictures in (quick, known, heat, mask))
            drawn = _draw(night, frame, rule, *asked)
            if drawn is None:
                missing.append(f"{frame.name}: the satellites' pictures are not complete yet")
                continue
            picture, seen_by, cloud = drawn
            files[f"{frame.name}.jpg"] = jpeg(picture)
            if frame is FRAMES[0]:
                files["small.jpg"] = jpeg(_narrow(picture, SMALL))
            facts = facts or {
                "made": str(last_night(datetime.now(UTC)) + timedelta(1)),
                "night": str(night),
                "morning": str(morning_of(night)),
                "seen": seen_at(night).isoformat(timespec="minutes"),
                "satellites": seen_by,
                "known": str(known_night),
                "cloud": cloud,
                "moon": round(moonlight(night), 2),
                "moonlit": nightphoto.moonlit(rule) >= 0.5,
            }
    if files:
        facts["files"] = list(files)
        files["last-night.json"] = json.dumps(facts, indent=2).encode()
    return files, missing


def _draw(
    night: date,
    frame: Frame,
    rule: np.ndarray,
    quick: dict[str, Future],
    known: Future,
    heat: dict[str, Future],
    mask: Future,
) -> tuple[np.ndarray, list[str], float | None] | None:
    """The picture for one screen, its satellites and the share under cloud. None if something has not arrived yet."""
    quick = _arrived(quick)
    if _together(quick, frame) < FULL:
        return None
    clouds = _arrived({CLOUD_WATCHER: mask}, 0.9).get(CLOUD_WATCHER)
    ground = None
    if heat:
        heat = _arrived(heat)
        complete = _together(heat, frame) >= FULL
        heat = {name: _kelvin(picture) for name, picture in heat.items()}
        ground = ground_of(night, frame, heat.get(CLOUD_WATCHER), clouds)
        if nightphoto.moonlit(rule) < 0.5 and not (complete and ground is not None):
            return None  # nobody would see that clouds hide the towns
    known = np.nan_to_num(light(known.result()[..., 0]), copy=False)
    seen = {}
    for name in list(quick):
        picture = quick.pop(name)
        # The last cells before the edge of the data are much too bright.
        there = nightphoto.blur(nightphoto.half(picture[..., 1] > 0), 3) > 0.999
        seen[name] = np.where(there, nightphoto.seen_light(picture[..., 0], known, rule), np.nan)
    del picture
    known = nightphoto.half(known)
    return photograph(frame, night, rule, seen, known, heat, ground), list(seen), share_under_cloud(clouds, known, frame)


def satellites(night: date) -> list[str]:
    """The two newest satellites of that night, first the one with the cloud mask."""
    working = [name for name, (first, last) in SATELLITES.items() if first <= night <= (last or night)]
    return sorted(working[-2:], key=lambda name: name != CLOUD_WATCHER)


def _arrived(asked: dict[str, Future], least: float = 0.01) -> dict[str, np.ndarray]:
    """The pictures with data in at least this share of the frame."""
    pictures = {}
    for name, answer in asked.items():
        with suppress(NoPicture):
            if filled(answer.result()) >= least:
                pictures[name] = answer.result()
    return pictures


def _together(pictures: dict[str, np.ndarray], frame: Frame) -> float:
    """The share of the frame that at least one satellite has sent."""
    return filled(np.max(list(pictures.values()), axis=0), frame.bright) if pictures else 0.0


def _kelvin(picture: np.ndarray) -> np.ndarray:
    return np.where(picture[..., 1] > 0, nightphoto.kelvin(picture[..., 0]), np.nan)


def ground_of(night: date, frame: Frame, heat: np.ndarray | None, clouds: np.ndarray | None) -> np.ndarray | None:
    """How warm the ground is, from the cloud mask and the heat of the same pass, or of the newest earlier one.

    In India the ground of 16 nights ago is within some ten degrees of tonight's, and clouds are much colder.
    """
    for days in (0, 1, 2, 4, 8, 16):
        with suppress(NoPicture):
            if days:
                before = night - timedelta(days)
                clouds = download(MASK.format(CLOUD_WATCHER), before, frame, colour=1)
                if filled(clouds) < 0.9:
                    continue
                heat = _kelvin(download(HEAT.format(CLOUD_WATCHER), before, frame))
            if heat is None or clouds is None:
                continue
            clear = (clouds[..., 0] < CLEAR) & (clouds[..., 1] > 0) & ~np.isnan(heat)
            if clear.any():
                return nightphoto.ground_heat(np.nan_to_num(heat), clear)
    return None


def share_under_cloud(clouds: np.ndarray | None, known: np.ndarray, frame: Frame) -> float | None:
    """Of the lit land between 8 and 31 N, 72 and 88 E, which is most of India."""
    if clouds is None:
        return None
    lat, lon = frame.places()
    land = (known > 0.5) & (lat > 8) & (lat < 31) & (lon > 72) & (lon < 88) & (clouds[..., 1] > 0)
    return round(float((clouds[..., 0][land] > CLOUDY).mean()), 2) if land.any() else None


# --- files


def jpeg(picture: np.ndarray, largest: int = LARGEST) -> bytes:
    """As good as the limit allows. The colour stays as sharp as the brightness, for the sake of small towns."""
    usual = ImageFile.MAXBLOCK
    ImageFile.MAXBLOCK = max(usual, picture.size)  # Pillow's own buffer is too small for much detail
    try:
        for quality in range(92, 20, -4):
            file = io.BytesIO()
            Image.fromarray(picture).save(file, "JPEG", quality=quality, subsampling=0, optimize=True, progressive=True)
            if file.tell() <= largest:
                break
    finally:
        ImageFile.MAXBLOCK = usual
    return file.getvalue()


def _narrow(picture: np.ndarray, width: int) -> np.ndarray:
    height = round(picture.shape[0] * width / picture.shape[1])
    return np.asarray(Image.fromarray(picture).resize((width, height), Image.Resampling.LANCZOS))


def save(files: dict[str, bytes], folder: Path) -> None:
    """All files together: nobody can load half a picture, and a full disk leaves the old ones as they were."""
    folder.mkdir(parents=True, exist_ok=True)
    parts = {name: folder / f".{name}.{os.getpid()}.part" for name in files}
    try:
        for name, content in files.items():
            parts[name].write_bytes(content)
        for name, part in parts.items():
            part.replace(folder / name)
    finally:
        for part in parts.values():
            part.unlink(missing_ok=True)


def tidy(folder: Path, now: datetime) -> None:
    """A night is 100 MB of downloads. Nobody else uses them."""
    for file in folder.glob("*.png"):
        with suppress(FileNotFoundError):  # another run was faster
            if now - datetime.fromtimestamp(file.stat().st_mtime, UTC) > KEEP:
                file.unlink()


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m pipeline.lastnight", description=__doc__.split("\n")[0])
    parser.add_argument("--night", type=date.fromisoformat, help="date of the evening, as 2026-12-25 (default: last night)")
    now = datetime.now(UTC)
    night = parser.parse_args(arguments).night or last_night(now)
    try:
        files, missing = make(night)
    except NoPicture as problem:
        files, missing = {}, [str(problem)]
    if files:
        save(files, site() / "wallpaper")
        tidy(work() / "lastnight", now)
        print(f"night of {night}: {', '.join(files)} in {site() / 'wallpaper'}")
    if missing:
        print(f"night of {night}: {'; '.join(missing)}. The older files stay.", file=sys.stderr)
        return OLD_PICTURE
    return 0


if __name__ == "__main__":
    sys.exit(main())
