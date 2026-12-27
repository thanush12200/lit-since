"""Which daytime pictures of a place show the ground clearly.

Sentinel-2 has photographed India since the autumn of 2015. Before the light: the oldest really clear
picture of a dry season. Now: the newest one, if possible from the same weeks of the year, when the fields
have the same colour.
"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, timedelta
from statistics import median_low

import numpy as np

from .sentinel import Scene, Square, crop, search

FIRST = 2015  # the first dry season with pictures began in this year
DRY = (11, 12, 1, 2, 3)  # months in which the sky over most of India is clear
NEW = timedelta(420)  # so that today can be compared with every month of the season
FORTNIGHT = 14
ENOUGH = 2  # scenes of a fortnight. Where two strips of the satellite overlap there are up to six
EMPTY = 0.5  # with more hidden than this a scene is not one of them
AT_ONCE = 4  # questions to the server

# Cells of 20 metres, the size of the kinds of ground. In larger ones the server mixes their numbers, and dark
# ground (2) beside plants (4) becomes a shadow (3)
SMALL = 250
# What the makers of the data call no data, broken, a shadow, and three kinds of cloud
HIDDEN = (0, 1, 3, 8, 9, 10)
CLEAN = 0.01  # with more hidden than this, the brightest cells of a picture can be clouds
DARKEST, BRIGHT, BRIGHTEST = 2, 95, 98  # percent of the cells. Haze lights up the darkest
DEEP = 0.02  # as dark as woods and water: below it no picture is clearer than another
VEIL = 0.02  # more blue than half of the red in the darkest cells: haze is blue, soil is not
BROWN = 0.008  # less blue than this in them: more haze was taken away than there was
CONTRAST = 0.9  # of what is usual at a place. With less a picture is flat
GLARE = 0.03  # more blue than usual in the bright cells. Ripe fields stay below it, clouds do not

# What speaks against a picture, in marks. One mark is about what the eye begins to notice
CLOUD_MARKS, HAZE_MARKS, VEIL_MARKS, BROWN_MARKS, FLAT_MARKS, GLARE_MARKS = 500, 100, 300, 500, 200, 100
YEAR = 2  # for each year that the picture from before the light is younger
LAST_WINTER = 1  # for a picture of today that is a year old
WEEKS = 1 / 15  # for each day of the season between the two pictures
WORST = 10  # with more marks than this no picture is better


@dataclass(frozen=True)
class Look:
    """How well the ground can be seen in a scene."""

    scene: Scene
    hidden: float  # the share of the square under clouds, in their shadow or without data
    red: float  # the light of the darkest cells
    blue: float
    bright: float  # the blue light of the bright cells. Clouds that the makers of the data missed raise it
    contrast: float  # between the darkest and the brightest cells. Mist takes it away

    @property
    def haze(self) -> float:
        return (self.red + self.blue) / 2


def marks(look: Look, others: list[Look]) -> float:
    """What speaks against a picture. The others show how dark this place can be, and what is usual for it."""
    clearest = min((other.haze for other in others if other.hidden < 0.1), default=0)
    clean = [other for other in others if other.hidden < CLEAN] or [look]
    usual = median_low(other.contrast for other in clean)
    return (
        CLOUD_MARKS * look.hidden
        + HAZE_MARKS * max(0, look.haze - max(clearest, DEEP))
        + VEIL_MARKS * max(0, look.blue - look.red / 2 - VEIL)
        + BROWN_MARKS * max(0, BROWN - look.blue)
        + FLAT_MARKS * max(0, CONTRAST * usual - look.contrast)
        + GLARE_MARKS * max(0, look.bright - median_low(other.bright for other in clean) - GLARE)
    )


def look(scene: Scene, square: Square) -> Look:
    ground, kinds = crop(scene, square, SMALL)
    ground = ground.reshape(len(ground) // 2, 2, -1, 2, 3).mean(axis=(1, 3))  # 40 metres are enough for the light
    dark, bright, brightest = np.percentile(ground, (DARKEST, BRIGHT, BRIGHTEST), axis=(0, 1)).tolist()
    red, green, blue = dark
    return Look(scene, float(np.isin(kinds, HIDDEN).mean()), red, blue, bright[2], brightest[1] - green)


def looks(square: Square, first: date, last: date) -> list[Look]:
    """The least cloudy scenes of each fortnight in the dry season."""
    fortnights = {}
    for scene in sorted(search(square, first, last), key=lambda scene: scene.cloud):
        if scene.day.month in DRY:
            fortnights.setdefault(scene.day.toordinal() // FORTNIGHT, []).append(scene)
    with ThreadPoolExecutor(AT_ONCE) as pool:
        seen = pool.map(lambda scenes: _enough(scenes, square), fortnights.values())
        return [one for some in seen for one in some]


def _enough(scenes: list[Scene], square: Square) -> list[Look]:
    """In the first winter many scenes have no data for a place, although the list says that they hold it."""
    seen = []
    for scene in scenes:
        seen.append(look(scene, square))
        if sum(one.hidden <= EMPTY for one in seen) == ENOUGH:
            break
    return seen


def choose(square: Square, *, until: date | None = None, today: date | None = None) -> tuple[Look | None, Look | None]:
    """The best picture from before the light, taken before `until`, and the best one of today."""
    today = today or date.today()
    then = _before(square, until or today - NEW)
    return then, _now(square, then, today)


def _before(square: Square, until: date) -> Look | None:
    """The oldest clear picture. One from a later year must be much clearer."""
    old, best = [], None
    for late, year in enumerate(range(FIRST, until.year + 1)):
        first, last = date(year, 11, 1), min(date(year + 1, 3, 31), until - timedelta(1))
        if last < first or (best and marks(best, old) + YEAR * _late(best) < YEAR * late):
            break  # not even a perfect picture could win any more
        old += looks(square, first, last)
        best = min(old, key=lambda look: (marks(look, old) + YEAR * _late(look), look.scene.day), default=None)
    return best if best and marks(best, old) <= WORST else None


def _now(square: Square, then: Look | None, today: date) -> Look | None:
    """The newest clear picture, if possible from the same weeks of the year."""
    new = looks(square, today - NEW, today)

    def against(look: Look) -> float:
        weeks = WEEKS * _apart(look.scene.day, then.scene.day) if then else 0
        return marks(look, new) + weeks + LAST_WINTER * ((today - look.scene.day).days // 330)

    best = min(new, key=lambda look: (against(look), -look.scene.day.toordinal()), default=None)
    return best if best and marks(best, new) <= WORST else None


def _late(look: Look) -> int:
    """How many dry seasons had passed."""
    return (look.scene.day - timedelta(181)).year - FIRST


def _apart(one: date, other: date) -> int:
    """Days between two days of the year."""
    days = abs(one.timetuple().tm_yday - other.timetuple().tm_yday)
    return min(days, 365 - days)
