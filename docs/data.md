# Files

The pipeline is a set of small programs, `python -m pipeline.<name>`. They pass files to each other.

`work/` holds NASA's pictures and everything in between. `web/public/data/` holds what the website
loads. Neither is in git. `LIT_WORK` and `LIT_SITE` move them (see `pipeline/paths.py`), so that
several copies of the project can share one download.

Rules for every file:

- Large pictures cover the window `INDIA` in `pipeline/pictures.py`: 7168 × 7680 of NASA's cells,
  67.5 to 99 E, 4.5 to 38.25 N, first row in the north.
- Light in a picture is stored as NASA's grey steps (`to_grey`), light in JSON as a number in
  nW/cm²/sr with two decimals.
- Dates are the evening of the night, as `2026-12-25`.
- Every JSON file says when it was made (`made`) and from which nights.

## In `work/`

| File | Made by | Content |
|---|---|---|
| `nasa/*.png` | `pictures.fetch(folder=…)` | pictures as NASA sent them |
| `eras/early.png`, `eras/late.png` | `eras` | usual light of every cell in 2012–14 and in 2024–26: about 70 moonless nights each, the mean without the brightest and the darkest sixth |
| `eras/eras.json` | `eras` | the nights, how sure the light is, and how much brighter the satellite reads today |
| `eras/around.npz` | `eras` | the light around India in both periods, in cells of 8 × 8, from six nights each |
| `osm/places.json`, `osm/sites.json`, `osm/closed.json` | `osm` | towns with their names, sites that shine at night, areas that are never shown |
| `towns.json` | `towns` | every place with its names, its light and the light it shares with others |
| `history/2013.npz` | `history` | one year, one night a week: for each light the slice, the brightness, seen or not |
| `history/2013.png` | `history` | middle value of the year for every cell |
| `lights.json` | `lights` | bright lights far from any town, with the year each one came on |

## In `web/public/data/`

| File | Made by | Content |
|---|---|---|
| `map/map.json`, `map/*.webp`, `map/tiles/*.webp` | `eras` | the amber and white map in three sharpnesses |
| `places.json` | `towns` | names, places and lights for the search |
| `river/<light>.webp`, `river/<light>.json` | `history` | one line of 48 cells a week since 2012, and which weeks were seen |
| `new-lights.json`, `daylight/<light>-*.webp` | `lights`, `daylight` | the daily place |
| `changes.json` | `changes` | what became darker or brighter, and why |
| `wallpaper/*.jpg` | `lastnight` | last night's photo for the lock screen |

### `towns.json` (in `work/`)

```json
{
  "made": "2026-12-26",
  "lights": [{"id": 236, "lat": 15.2688, "lon": 76.3879, "x": 2022, "y": 5229, "light": 24.45,
              "state": "Karnataka", "name": "Hosapete", "places": [1269935]}],
  "places": [{"id": 1269935, "name": "Hosapete", "kannada": "ಹೊಸಪೇಟೆ", "hindi": "होसपेट", "other": ["Hospet"],
              "state": "Karnataka", "lat": 15.2695, "lon": 76.3871, "people": 206167, "light": 236}]
}
```

A light is the brightest spot of one or more places: `x` and `y` are its cell in the window `INDIA`,
`light` is the mean of the 9 × 9 cells around it. The number of a light never changes once it is
published, because the files of its river are named after it.

### `eras/eras.json` (in `work/`)

```json
{
  "made": "2026-12-26",
  "satellite": "SNPP",
  "early": ["2012-01-23", "…"],
  "late": ["2024-01-02", "…"],
  "spread": {"early": ["2012-01-23", "…"], "late": ["2024-01-10", "…"]},
  "steady": {"factor": 1.116, "places": {"Osaka": 1.126, "Madrid": 1.034}},
  "drawn": {"Bihar": {"bright_cells": 72831, "dark_then": 0.433, "new_light": 0.6951, "halves_disagree": 0.0011}},
  "measured": {"Bihar": {"bright_cells": 72831, "dark_then": 0.5422, "new_light": 0.7256, "halves_disagree": 0.0011}}
}
```

- `early` and `late` are all nights of a period. `spread` are the 33 of them that are spread evenly over
  the months and over the sides from which the satellite looks. They are enough for the places far away
  and, six of them, for the countries around India.
- `steady.factor` says how much brighter places that did not grow look today (see
  [measurements](measurements.md)). `drawn` compares the light now with the early light times this factor,
  as the map does. `measured` compares the two as they are, like `early.png` and `late.png`.
- For each box: how many cells are bright now (1.3 or more), the share of these that was dark then (under
  0.5), the share of today's light that is new, and the share of bright cells that one half of the nights
  calls new while the other half clearly does not.

### `map/map.json`

```json
{
  "made": "2026-12-26",
  "early": {"first": "2012-01-23", "last": "2014-12-30", "nights": 69},
  "late": {"first": "2024-01-02", "last": "2026-04-21", "nights": 65},
  "pictures": [
    {"name": "around", "file": "around.webp", "west": 39.9375, "north": 60.1875, "east": 125.4375, "south": -15.1875, "width": 2432, "height": 2144},
    {"name": "india", "file": "india.webp", "west": 67.5, "north": 38.25, "east": 99.0, "south": 4.5, "width": 1792, "height": 1920},
    {"name": "fine", "file": "fine.webp", "west": 67.5, "north": 38.25, "east": 99.0, "south": 4.5, "width": 3584, "height": 3840}
  ],
  "tiles": {"folder": "tiles", "size": 512, "columns": 14, "rows": 15, "west": 67.5, "north": 38.25, "degrees": 2.25, "empty": ["1-7"]}
}
```

Each picture is grey and holds two maps, one above the other: the upper half is the light of
2012–14, the lower half the light of 2024–26. `width` and `height` are those of one half. A tile is
`tiles/<row>-<column>.webp`, built in the same way, with a border of two extra cells on every side
of both halves, so that neighbours join without a seam: 516 cells wide, 2 × 516 high. Tiles without
light are left out and listed under `"empty"`. A grey value g stands for the light 10^((g − 0.5) / 159.3) − 1.

- The upper half is already on the scale of today: the early light times `steady.factor`. Amber is the
  smaller of the two halves, white is what the lower half has more.
- Light under about 0.5 is the glow of the ground, thin cloud or noise. Do not draw it.
- When cells are put together, the light of the new cell is the root of the mean of the squares. So a lone
  lamp stays a visible point and a city does not grow. In `around`, the last step is a plain average, which
  gives it the brightness of `india` where the two meet.
- `around` is black inside India, except for a rim of 1.6 degrees. Lay `india` over it, blended over at most
  that much.
- `fine` is 7,680 rows high with both halves. Many phones take at most 4,096 in one texture, so load the
  halves one after the other.

### `places.json`

```json
{
  "made": "2026-12-26",
  "fields": ["name", "kannada", "hindi", "state", "lat", "lon", "light"],
  "places": [["Hosapete", "ಹೊಸಪೇಟೆ", "होसपेट", "Karnataka", 15.2695, 76.3871, 412]],
  "lights": [[15.2710, 76.3890, 9.84]]
}
```

`light` is a position in `lights`: latitude and longitude of the brightest spot, and its light now.
Two places that share one light have the same number. A name that no source gives is an empty text;
names are never made up or translated by a program.

### `river/<light>.webp`

Grey, 48 cells wide (west to east through the light), one row a week, the first row in January
2012. The JSON file beside it holds the first night, the step in days, the weeks that were not seen,
the light of each year, the number of clear nights behind it, and `since`: the year the light came
on, `"before 2012"`, or nothing when there are fewer than nine clear nights a year to tell.
