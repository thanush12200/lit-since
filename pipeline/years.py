"""All years of every light: `python -m pipeline.years`.

Joins the years that pipeline.history has finished. For every light it says how bright it was in each
year and since when it has been on, and draws its river: one row a week, 48 cells from west to east.
"""

import argparse
import io
import json
from bisect import bisect_left
from collections.abc import Sequence
from datetime import date
from itertools import pairwise
from pathlib import Path

import numpy as np
from PIL import Image

from pipeline.history import FIRST, LAST, SLICE, lights_of, weeks
from pipeline.paths import site, work
from pipeline.spots import FIRST_FAR, FOLLOWED

LOOKS = 9  # clear weeks that a year needs
QUALITY = 60  # of the river, lower for the few restless places that would not fit
ROOM = 8000  # bytes for both files of a light

BEFORE_2012 = "before 2012"

OPEN_LAND = 0.5  # nW/cm2/sr: fields and forests have 0.2 to 0.7
DARK = 0.75  # a place below this cannot be told from open land
START = 3  # times the light of the years before
STAYS = 2
LIT = START * OPEN_LAND  # a place with this much is clearly lit
ALONE = 2  # times as bright must a start in the last year be, because no later year can confirm it

OTHERS = 20  # towns of a state. A rank among fewer says little


def since(light: Sequence[float], first: int = 2012) -> tuple[int | str | None, bool]:
    """The first year from which a light stays on, and whether it came slowly.

    `light` has one value a year, nan where too few nights were clear. A year is a start when the place
    was dark before it, when it has three times the light of the three years before, and when the light
    stays. A place that grew step by step out of the dark gets the first year from which it stays clearly
    brighter than open land. One that was clearly lit in its first year never gets a later one.
    "before 2012": it was never as dark as open land. None: nobody can tell, or it is dark today.
    """
    known = [(first + i, float(value)) for i, value in enumerate(light) if not np.isnan(value)]
    years, values = [year for year, _ in known], [value for _, value in known]
    if not known:
        return None, False
    if values[0] < LIT:
        for i in range(1, len(known)):
            before = max(OPEN_LAND, float(np.median(values[max(0, i - 3) : i])))
            if _dark_again(values[:i]) and _begins(values[i:], START * before, STAYS * before):
                return _sure(years, i), False
        if min(values[:3]) < DARK:
            for i in range(1, len(known) - 1):
                if _begins(values[i:], LIT, STAYS * OPEN_LAND):
                    year = _sure(years, i)
                    return year, year is not None
            return None, False
    if years[0] == 2012 and np.median(values[-3:]) >= DARK and not _went_out(values):
        return BEFORE_2012, False
    return None, False


def came(light: Sequence[float | None], first: int = 2012) -> int | None:
    """The middle of the three years in which most of the new light of a place came.

    For places that had a little light in 2012 and never were dark, so that `since` says nothing about them.
    More than half of all that was added since 2012-14 came after the year before these three, and until the
    last of them. None: the light grew evenly, it is less than twice the light of 2012-14, or too few years
    were seen.
    """
    known = {first + i: float(value) for i, value in enumerate(light) if value is not None and not np.isnan(value)}
    years, last = sorted(known), first + len(light) - 1
    early = [known[year] for year in years if year < first + 3]
    late = [known[year] for year in years if year > last - 3]
    if not early or not late:
        return None
    start, now = float(np.median(early)), float(np.median(late))
    if now < STAYS * max(start, OPEN_LAND):
        return None
    half, quarter = (start + now) / 2, (3 * start + now) / 4
    passed = next((year for i, year in enumerate(years) if _begins([known[one] for one in years[i:]], half, quarter)), None)
    if passed is None:
        return None
    added = {
        year: known[year + 1] - known[year - 2]
        for year in (passed - 1, passed, passed + 1)
        if year + 1 in known and year - 2 in known
    }
    most = [year for year in added if added[year] > (now - start) / 2]
    return max(most, key=lambda year: (year == passed, added[year]), default=None)


def _begins(values: Sequence[float], start: float, least: float) -> bool:
    """Whether a light comes on in the first of these years, and stays."""
    first, *later = values
    return first >= (start if later else ALONE * start) and _stays(later, least)


def _stays(later: Sequence[float], least: float) -> bool:
    """One dark year is forgiven when the light had been on for two years. Two in a row are the end."""
    on = [True] + [value >= least for value in later]
    return all(on[i] or (i > 1 and on[i - 1]) for i in range(1, len(on)))


def _dark_again(before: Sequence[float]) -> bool:
    """Whether a place had never been lit, or had gone out: for two years, or for one after a single bright one."""
    lit = [value >= LIT for value in before]
    if not any(lit):
        return True
    last = max(i for i, one in enumerate(lit) if one)
    after, single = before[last + 1 :], last == 0 or not lit[last - 1]
    return len(after) >= (1 if single else 2) and all(value < DARK for value in after)


def _went_out(values: Sequence[float]) -> bool:
    return any(max(pair) < DARK for pair in pairwise(values))


def _sure(years: list[int], i: int) -> int | None:
    """The year, or nothing when the one before it was not seen: the light may have come on then."""
    return years[i] if years[i - 1] == years[i] - 1 else None


def join(tables: list[Path]) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """The lights, and for every week since 2012 their slices, their brightness and whether they were seen."""
    row = {night: i for i, night in enumerate(weeks())}
    lights = None
    for table in tables:
        with np.load(table) as year:
            if lights is None:
                lights = year["lights"]
                slices = np.zeros((len(row), len(lights), SLICE), np.uint8)
                bright = np.full((len(row), len(lights)), np.nan, np.float32)
                seen = np.zeros((len(row), len(lights)), bool)
            if not np.array_equal(year["lights"], lights):
                raise ValueError(f"{table.name} was made for other lights: run pipeline.history again for this year")
            at = [row[night] for night in year["nights"].astype(object)]
            slices[at], bright[at], seen[at] = year["slices"], year["light"], year["seen"]
    return lights, slices, bright, seen


def yearly(nights: list[date], bright: np.ndarray, seen: np.ndarray, years: Sequence[int]) -> tuple[np.ndarray, np.ndarray]:
    """The middle of the clear weeks of each year (first axis), and how many there were."""
    in_year = np.array([night.year for night in nights])
    values, number = np.full((len(years), bright.shape[1]), np.nan), np.zeros((len(years), bright.shape[1]), int)
    for i, year in enumerate(years):
        good = seen & (in_year == year)[:, None] & ~np.isnan(bright)
        number[i] = good.sum(axis=0)
        enough = number[i] >= LOOKS
        values[i, enough] = np.nanmedian(np.where(good, bright, np.nan)[:, enough], axis=0)
    return values, number


def once_a_year(rows: np.ndarray, seen: np.ndarray, years: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The river of a town near a border: every week shows the middle of its year.

    So nobody can read from it when the lights went out there for some days. `years` has the year of each row.
    """
    rows, seen = rows.copy(), seen.copy()
    for year in np.unique(years):
        weeks_of_year = years == year
        good = weeks_of_year & seen
        enough = good.sum() >= LOOKS
        rows[weeks_of_year] = np.median(rows[good], axis=0).round() if enough else 0
        seen[weeks_of_year] = enough
    return rows, seen


def ranks(towns: list[dict]) -> dict[int, dict]:
    """How many of the other towns in its state have grown less than a town since 2012-14."""
    growth = {}
    for town in towns:
        if town["light"] >= FOLLOWED:
            times = (town["light"] + OPEN_LAND) / (town["before"] + OPEN_LAND)
            growth.setdefault(town["state"], {})[town["id"]] = times
    told = {}
    for state, grown in growth.items():
        order, others = sorted(grown.values()), len(grown) - 1
        if others >= OTHERS:
            for number, times in grown.items():
                told[number] = {"state": state, "more_than": bisect_left(order, times), "of": others}
    return told


def filled(rows: np.ndarray) -> np.ndarray:
    """Cells without data take the last value above them, so that a gap never looks like darkness."""
    last = np.maximum.accumulate(np.where(rows, np.arange(len(rows))[:, None], 0), axis=0)
    rows = np.take_along_axis(rows, last, axis=0)
    first = np.argmax(rows != 0, axis=0)  # and the first rows take the first value below
    return np.where(rows, rows, rows[first, np.arange(rows.shape[1])])


def _packed(rows: np.ndarray, room: int) -> bytes:
    for quality in range(QUALITY, 0, -5):
        file = io.BytesIO()
        Image.fromarray(rows).save(file, "WEBP", quality=quality, method=6)
        if file.tell() <= room:
            break
    return file.getvalue()


def build(folder: Path, public: Path, *, today: date | None = None) -> int:
    """Write river/<light>.webp and .json for the website and history/years.json for the other parts.

    The rivers of lights far from any town stay in `folder`: what nobody has named is not shown.
    """
    tables = sorted((folder / "history").glob("20??.npz"))
    if not tables:
        raise FileNotFoundError(f"no finished year in {folder / 'history'}: run pipeline.history first")
    lights, slices, bright, seen = join(tables)
    if not np.array_equal(lights, lights_of(folder)):
        raise ValueError(f"the years in {folder / 'history'} have another list of lights: run pipeline.history again")
    years = list(range(FIRST.year, LAST.year + 1))
    values, number = yearly(weeks(), bright, seen, years)
    values = values.round(2)
    towns = json.loads((folder / "towns.json").read_text())["lights"]
    near_border, grown = {town["id"] for town in towns if town["yearly"]}, ranks(towns)
    year_of = np.array([night.year for night in weeks()])
    made = (today or date.today()).isoformat()
    for place in (public, folder):
        (place / "river").mkdir(parents=True, exist_ok=True)

    told = []
    for i, light in enumerate(lights[:, 0].tolist()):
        start, slowly = since(values[:, i], first=FIRST.year)
        one = {
            "light": [None if np.isnan(value) else float(value) for value in values[:, i]],
            "nights": number[:, i].tolist(),
            "since": start,
            "slowly": slowly,
        }
        told.append({"id": light, **one})
        rows, looks = slices[:, i], seen[:, i]
        if light in near_border:
            rows, looks = once_a_year(rows, looks, year_of)
        about = {
            "made": made,
            "light": light,
            "first": FIRST.isoformat(),
            "step": 7,
            "weeks": len(slices),
            "yearly": light in near_border,
            "seen": "".join("1" if week else "0" for week in looks),
            "years": {"first": FIRST.year, "light": one["light"], "nights": one["nights"]},
            "since": start,
            "slowly": slowly,
        }
        if light in grown:
            about["grown"] = grown[light]
        text = json.dumps(about, separators=(",", ":"))
        river = (public if light < FIRST_FAR else folder) / "river"
        (river / f"{light}.json").write_text(text)
        (river / f"{light}.webp").write_bytes(_packed(filled(rows), ROOM - len(text)))

    everything = {"made": made, "years": [int(table.stem) for table in tables], "first": FIRST.year, "lights": told}
    (folder / "history" / "years.json").write_text(json.dumps(everything, separators=(",", ":")))
    return len(lights)


def main(arguments: list[str] | None = None) -> None:
    argparse.ArgumentParser(prog="python -m pipeline.years", description=__doc__.split("\n")[0]).parse_args(arguments)
    print(build(work(), site()), "rivers")


if __name__ == "__main__":
    main()
