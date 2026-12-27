"""One night as a photograph: what the satellites measured becomes towns, clouds and moonlight.

Nothing is downloaded here. Light is in nW/cm2/sr and heat in kelvin. Arrays have the size of the
finished picture, except the greys, which are twice as large: a mean of four cells has less noise.
"""

from collections.abc import Iterable
from datetime import date
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from pipeline.nights import morning_of
from pipeline.pictures import CAP

FONT = Path(__file__).with_name("fonts") / "AnekLatin.ttf"

# NASA paints heat from dark blue over red to white. The red part alone gives the kelvin within 1.1.
_RED = (0, 61, 145, 165, 197, 255)
_KELVIN = (180.3, 210.4, 240.5, 250.5, 270.6, 305.7)

FAINT, SURE = 0.3, 0.7  # below FAINT a known light is the camera's noise, from SURE on it is a village

STRANGE = 12  # kelvin: a cell that differs so much from the ground around it does not show the ground


# --- from grey to light


def light_scale(grey: np.ndarray, measured: np.ndarray) -> np.ndarray:
    """The light behind each of the 256 greys of a night.

    NASA brightens its quick pictures anew every night, but with one rule for the whole Earth. Ground
    that is also known in real light, anywhere, therefore gives the rule for India.
    """
    middle = np.full(256, np.nan)
    for step in range(256):
        same = measured[grey == step]
        if len(same) > 20:
            middle[step] = np.median(same)
    found = np.flatnonzero(~np.isnan(middle))
    if len(found) < 100:
        raise ValueError(f"only {len(found)} greys in the sample")
    return np.interp(np.arange(256), found, np.maximum.accumulate(middle[found])).astype(np.float32)


def seen_light(grey: np.ndarray, known: np.ndarray, scale: np.ndarray) -> np.ndarray:
    """What one satellite saw, half as large. `known` is the known light in the size of `grey`."""
    seen = scale[grey]
    white = grey >= 254  # "this bright or brighter": the known light says how bright a city is
    seen[white] = np.maximum(seen[white], known[white])
    return half(seen)


def moonlit(scale: np.ndarray) -> float:
    """1 when the moon shows the clouds, 0 when it is too dark, and a mixture in between.

    The light that NASA draws in the middle grey is 0.2 to 0.4 without moonlight and 13 under a full moon.
    The phase alone does not tell: a half moon may have set before the satellites came.
    """
    return float(_smooth(np.log(max(scale[128], 1e-3)), np.log(0.6), np.log(2.0)))


def kelvin(picture: np.ndarray) -> np.ndarray:
    """The heat of a picture that has red and alpha, nan where nothing has arrived.

    NASA has no colour for the coldest cells of a storm, one or two of them here and there. They are as cold as the
    coldest cell beside them.
    """
    heat = np.interp(np.arange(256), _RED, _KELVIN).astype(np.float32)[picture[..., 0]]
    heat[picture[..., 1] == 0] = np.inf
    heat = np.where(np.isinf(heat), -_brightest_near(-heat), heat)
    return np.where(np.isinf(heat), np.nan, heat)


# --- towns


def without_shine(known: np.ndarray, size: int = 32) -> np.ndarray:
    """The known lights without the faint shine of the sky that NASA's correction leaves in some nights.

    The shine is what the darkest places within some 200 km still have. It would turn into amber fog.
    """
    height, width = known.shape
    wide = np.pad(known, ((0, -height % size), (0, -width % size)), mode="edge")
    dark = np.percentile(wide.reshape(len(wide) // size, size, -1, size), 10, axis=(1, 3)).astype(np.float32)
    dark = np.minimum(-_brightest_near(-dark), 1)
    return np.clip(known - _widen(_around(dark), size, known.shape), 0, None)


def towns(seen: np.ndarray, known: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Split a night into the light of towns and the rest: moonlit ground, sea and cloud.

    Under a cloud the pattern of the known lights is gone, and then nothing there counts as a lamp.
    """
    known = known * _smooth(known, FAINT, SURE)
    beside_known = _brightest_near(known) > 0
    ground, pattern, unexplained = _line(np.minimum(seen, CAP), known)
    over = np.clip(seen - ground, 0, None) * pattern * beside_known
    lamps = np.clip(seen - ground - 0.3 * unexplained, 0, None) * pattern
    return np.minimum(lamps, 1.2 * known), seen - over


def _line(light: np.ndarray, known: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Fit a straight line around every cell: light = ground + share x known light.

    Gives the ground, how clearly the pattern of the known lights is seen, from 0 to 1, and how much
    light the line does not explain.
    """
    mean_light, mean_known = _near(light), _near(known)
    spread_known = _near(known * known) - mean_known**2
    spread_light = _near(light * light) - mean_light**2
    both = _near(light * known) - mean_light * mean_known
    share = np.clip(both / np.maximum(spread_known, 1e-3), 0, 1.2)
    pattern = _smooth(both / np.sqrt(np.maximum(spread_light * spread_known, 1e-4)), 0.4, 0.7)
    # In a large city the line is too steep, but the ground is nowhere darker than the darkest cells around.
    ground = np.maximum(mean_light - share * mean_known, _darkest_around(light))
    return ground, pattern, np.sqrt(np.maximum(spread_light - share * both, 0))


def unknown_lights(first: np.ndarray, second: np.ndarray, known: np.ndarray) -> np.ndarray:
    """Light that no map knows, such as fishing boats, where the sea or the land around it is black.

    Both satellites must have seen it, 50 minutes apart, within a cell. A flash of lightning is seen once.
    In moonlight a small cloud or a snowy hill looks the same, so nothing is drawn there.
    """
    found = []
    for seen in (first, second):
        middle, noise = _middle(seen, 16)
        dark = 1 - _smooth(middle, 0.5, 0.8)
        found.append(np.clip(seen - middle - 5 * noise - 0.4, 0, None) * dark)
    first, second = found
    both = np.maximum(np.minimum(first, _brightest_near(second)), np.minimum(second, _brightest_near(first)))
    return both * (_brightest_near(known) < FAINT)


# --- clouds


def clouds_by_moon(rest: np.ndarray, known: np.ndarray, moon: float) -> np.ndarray:
    """Clouds, fog and snow in moonlight, from 0 to about 1. `moon` is the light of open ground."""
    low, high = np.percentile(rest[known < FAINT], [1, 99.5])
    high = max(high, 2.5 * moon)  # a night without clouds must stay dark
    return _crisp((rest - low) / (high - low), 14) ** 1.35


def ground_heat(tonight: np.ndarray, before: Iterable[tuple[np.ndarray, np.ndarray]]) -> np.ndarray | None:
    """How warm the ground is, also below the clouds. None if no night has shown it.

    `tonight` is the heat of the cells that are clear, nan elsewhere. `before` are some nights not long ago, the
    newest last, each with its heat and with the cells that were clear.

    A cloud is colder than the ground, so the ground is at least as warm as on the warmest of these nights. It is
    also about as warm as the ground around it. Only a cell that was often clear may be much colder, like the top of
    a mountain, because NASA's mask sometimes calls a cold cloud clear. Then comes the weather: tonight the ground
    is as much warmer or colder as the clear cells within some 300 km are. When nobody knows which cells are clear
    tonight, the weather of the newest night is the best guess.
    """
    warmest, often, nights, newest = np.zeros_like(tonight), np.zeros_like(tonight), 0, tonight
    for heat, was_clear in before:
        seen = np.where(was_clear, heat, np.nan)
        warmest, often, nights = np.fmax(warmest, heat), often + ~np.isnan(seen), nights + 1
        newest = newest if np.isnan(seen).all() else seen
    tonight = newest if np.isnan(tonight).all() else tonight
    clear = ~np.isnan(tonight)
    if not often.any():
        warmest, often, nights = np.nan_to_num(tonight), clear.astype(np.float32), 1
    if not often.any():
        return None
    often /= nights
    usual = np.maximum(warmest, typical(warmest, often, 12) - STRANGE * often)
    change = np.where(clear, tonight - usual, 0)
    sure = clear & (np.abs(change - typical(change, clear, 64)) < STRANGE)
    return usual + typical(change, sure, 64)


def clouds_by_heat(heat: np.ndarray, ground: np.ndarray) -> np.ndarray:
    """Clouds of a night without moonlight, from 0 to about 1: the colder than the ground, the higher.

    Compared with the ground below it, because Tibet in winter is colder than many clouds. But a thick cloud is
    compared with a wide area, because nobody sees valleys and lakes through it.
    """
    cold, wide = (np.clip(warm - heat - 5, 0, None) for warm in (ground, blur(ground, 12)))
    height = cold + _smooth(cold, 10, 30) * (wide - cold)
    return _crisp(height / 85 * _smooth(cold, 0, 14), 12)


def _crisp(scene: np.ndarray, radius: float) -> np.ndarray:
    scene = np.clip(scene, 0, 1.1)
    return np.clip(scene + 0.4 * (scene - blur(scene, radius)) + 0.35 * (scene - blur(scene, 2.4)), 0, 1.2)


# --- the photograph


def _linear(colour) -> np.ndarray:
    colour = np.array(colour) / 255
    return np.where(colour <= 0.04045, colour / 12.92, ((colour + 0.055) / 1.055) ** 2.4).astype(np.float32)


GROUND, AMBER, WHITE, MOON = map(_linear, [(10, 13, 24), (255, 137, 0), (255, 232, 211), (184, 197, 220)])


def develop(clouds: np.ndarray, lamps: np.ndarray, clock: tuple[int, int] | None = None) -> np.ndarray:
    """The finished picture as red, green and blue. `clouds` is from 0 (none) to about 0.5.

    Light is added as light, before it becomes a colour value. Above `clock` the picture is darker,
    so that the time can be read, and it is untouched from the second row on.
    """
    strength = (np.minimum(lamps, CAP) / 32) ** 0.8
    glow = 0.32 * blur(strength, 1.4) + 0.16 * blur(strength, 5)
    shade = np.ones(len(lamps), np.float32)
    if clock:
        shade[:] = 0.55 + 0.45 * _smooth(np.arange(len(lamps)), *clock)
    picture = np.empty((*lamps.shape, 3), np.uint8)
    for top in range(0, len(lamps), 128):  # strips need much less memory than the whole picture
        rows = slice(top, top + 128)
        white = _smooth(np.log10(np.maximum(lamps[rows], 0.1)), 0.5, 1.5)[..., None]
        colour = AMBER * (1 - white) + WHITE * white
        light = GROUND + clouds[rows, :, None] * MOON + 1.05 * strength[rows, :, None] * colour + glow[rows, :, None] * AMBER
        light = np.clip(light / (1 + 0.12 * light), 0, 1)
        value = np.where(light <= 0.0031308, 12.92 * light, 1.055 * light ** (1 / 2.4) - 0.055)
        picture[rows] = value * shade[rows, None, None] * 255 + 0.5
    return picture


def two_lines(night: date) -> tuple[str, str]:
    morning = morning_of(night)
    return f"{morning.day} {morning:%B %Y}", "about 1:30 in the morning"


def stamp(picture: np.ndarray, lines: tuple[str, str], place: tuple[int, int], size: int) -> np.ndarray:
    """Write two small lines, the first one with its top left corner at `place` (column, row)."""
    left, top = place
    rows, columns = slice(max(top - size, 0), top + 4 * size), slice(max(left - size, 0), left + 18 * size)
    around = picture[rows, columns]
    text = Image.new("L", (around.shape[1], around.shape[0]))
    pen = ImageDraw.Draw(text)
    left, top = left - columns.start, top - rows.start
    for number, (line, weight, strength) in enumerate(zip(lines, (600, 450), (235, 190), strict=True)):
        font = ImageFont.truetype(FONT, size - 4 * number)
        font.set_variation_by_axes([weight, 100])  # the second axis is the width
        pen.text((left, top + number * round(1.25 * size)), line, fill=strength, font=font, anchor="la")
    shadow = np.asarray(text.filter(ImageFilter.GaussianBlur(size / 5)), np.float32)[..., None] / 255
    letters = np.asarray(text, np.float32)[..., None] / 255
    dark = around * (1 - np.clip(3 * shadow, 0, 0.7))
    written = picture.copy()
    written[rows, columns] = dark * (1 - letters) + np.array((255, 232, 211), np.float32) * letters + 0.5
    return written


# --- arithmetic of neighbours


def half(a: np.ndarray) -> np.ndarray:
    return _blocks(a, 2)


def blur(a: np.ndarray, radius: float) -> np.ndarray:
    if radius > 3:  # a wide blur hides detail, so a smaller picture is as good and much faster
        return _widen(blur(_blocks(a, 2), radius / 2), 2, a.shape)
    reach = int(3 * radius) + 1
    weights = np.exp(-0.5 * (np.arange(-reach, reach + 1) / radius) ** 2)
    weights = (weights / weights.sum()).astype(np.float32)
    for _ in range(2):
        wide = np.pad(a, ((reach, reach), (0, 0)), mode="edge")
        a = sum(weight * wide[i : i + len(a)] for i, weight in enumerate(weights)).T
    return a


def typical(a: np.ndarray, use: np.ndarray, size: int) -> np.ndarray:
    """The mean around every cell, in which `use` is the weight, from 0 to 1. Where it is small, look further away."""
    share = _around(_blocks(use.astype(np.float32), size))
    return _widen(_fill(_around(_blocks(a * use, size)), share), size, a.shape)


def _fill(total: np.ndarray, share: np.ndarray, enough: float = 0.25) -> np.ndarray:
    good = share >= enough
    own = total / np.maximum(share, 1e-6)
    if good.all():
        return own
    if min(total.shape) < 4:
        return np.where(good, own, total.sum() / max(share.sum(), 1e-6)).astype(np.float32)
    return np.where(good, own, _widen(_fill(_blocks(total, 2), _blocks(share, 2), enough), 2, total.shape))


def _near(a: np.ndarray) -> np.ndarray:
    """The mean within some 10 cells. A round window, because a square one can be seen around every city."""
    return blur(a, 4)


def _blocks(a: np.ndarray, size: int) -> np.ndarray:
    """The mean of every block of size x size cells."""
    if a.shape[0] % size or a.shape[1] % size:
        a = np.pad(a, ((0, -a.shape[0] % size), (0, -a.shape[1] % size)), mode="edge")
    return a.reshape(a.shape[0] // size, size, a.shape[1] // size, size).mean((1, 3), dtype=np.float32)


def _widen(a: np.ndarray, size: int, shape: tuple[int, int]) -> np.ndarray:
    wide = Image.fromarray(a).resize((a.shape[1] * size, a.shape[0] * size), Image.Resampling.BILINEAR)
    return np.asarray(wide)[: shape[0], : shape[1]]


def _around(a: np.ndarray) -> np.ndarray:
    wide = np.pad(a, 1, mode="edge")
    return sum(wide[i : i + a.shape[0], j : j + a.shape[1]] for i in range(3) for j in range(3)) / 9


def away_from(some: np.ndarray, size: int = 16) -> np.ndarray:
    """How many cells it is from everywhere to the nearest of `some` cells, give or take `size`."""
    square = np.where(_blocks(some.astype(np.float32), size) > 0, 0, 1e6)
    for _ in range(2):  # the best way down every column, then along every row
        step = np.arange(len(square))
        square = (square[None] + ((step[:, None] - step) ** 2)[..., None]).min(1).T
    return _widen(size * np.sqrt(square).astype(np.float32), size, some.shape)


def _middle(a: np.ndarray, size: int) -> tuple[np.ndarray, np.ndarray]:
    """The middle value of every block, and how far its cells usually are from it. Single lights do not count."""
    height, width = a.shape
    wide = np.pad(a, ((0, -height % size), (0, -width % size)), mode="edge")
    cells = wide.reshape(len(wide) // size, size, -1, size).swapaxes(1, 2).reshape(len(wide) // size, -1, size * size)
    middle = np.median(cells, axis=2, keepdims=True)
    noise = np.median(np.abs(cells - middle), axis=2)
    return _widen(_around(middle[..., 0]), size, a.shape), _widen(_around(noise), size, a.shape)


def _darkest_around(a: np.ndarray, size: int = 8) -> np.ndarray:
    """The smallest value within some 12 to 20 cells."""
    height, width = a.shape
    wide = np.pad(a, ((0, -height % size), (0, -width % size)), mode="edge")
    darkest = wide.reshape(len(wide) // size, size, -1, size).min((1, 3))
    return _widen(_around(-_brightest_near(-darkest)), size, a.shape)


def _brightest_near(a: np.ndarray) -> np.ndarray:
    """The largest value of the cell and its eight neighbours."""
    wide = np.pad(a, 1, mode="edge")
    of_rows = np.maximum(np.maximum(wide[:-2], wide[1:-1]), wide[2:])
    return np.maximum(np.maximum(of_rows[:, :-2], of_rows[:, 1:-1]), of_rows[:, 2:])


def _smooth(x, low: float, high: float) -> np.ndarray:
    """0 below `low`, 1 above `high`, and a soft step in between."""
    share = np.clip((x - low) / (high - low), 0, 1)
    return share * share * (3 - 2 * share)
