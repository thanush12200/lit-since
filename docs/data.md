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
| `osm/*.osm.pbf`, `geonames/`, `wikidata/` | `osm`, `towns` | what the sources sent. Delete a file to ask for it again |
| `osm/places.json`, `osm/sites.json`, `osm/states.json`, `osm/closed.json` | `osm` | towns and villages with their names, sites that shine at night, the outlines of the states, areas that are never shown |
| `towns.json` | `towns` | every place with its names, its light and the light it shares with others |
| `history/2013.npz` | `history` | one year, one night a week: for each light the slice, the brightness, seen or not |
| `history/2013.png` | `history` | middle value of the year for every cell, 0 over water and where nothing was seen |
| `history/years.json` | `years` | the light of every year for each light, and since when it has been on |
| `river/<light>.*` | `years` | the rivers of lights far from any town. They stay here until somebody has found out what shines |
| `lights.json` | `lights` | bright lights far from any town, and what the map has beside them |
| `known.json` | `known` | the lights of 18 places whose year is known, to check the years of all others |
| `daylight/<light>.*` | `daylight` | daytime pictures of bright new lights from before the light and of today, a sheet of them, and `look.json` with their dates. They stay here until somebody has found out what shines |
| `lastnight/*.png` | `lastnight` | NASA's pictures of the last night, in the shape of the two screens. Removed after three days |

### `history/2013.npz`

One night a week, the Tuesdays from 24 January 2012 to 27 October 2026, 771 in all. A year is about
10 MB and its picture 11 to 15 MB.

| Name | Size | Content |
|---|---|---|
| `nights` | weeks | the evening of each night |
| `lights` | lights × 3 | number, column and row of each light, from `towns.json`, `lights.json` and `known.json` |
| `slices` | weeks × lights × 48 | grey steps from west to east through the light, the mean of three rows, 0 for no data |
| `light` | weeks × lights | the mean light of the 9 × 9 cells around it |
| `seen` | weeks × lights | the sky was clear over at least half of these cells |
| `looks` | 480 × 448 | how many clear weeks are behind the picture of the year, in blocks of 16 × 16 cells |

The box of a town in the picture of the year is 3 to 6% darker than the middle of its weekly boxes,
so take all years from the same one of the two.

The pictures of all years are about 20 GB. The workflow `History` therefore makes the years on
GitHub's machines, three at a time. The release `history` is its store: the list of lights goes in
by hand, because it is not in git, and the finished years come out.

```bash
gh release create history --prerelease --title "History" --notes "Made from NASA's night pictures." work/{towns,lights,known}.json
gh workflow run history.yml -f years="[2013]"    # one year, to try it
gh workflow run history.yml                      # all years, about an hour and a half
gh release download history --dir work/history --pattern years.json --clobber
gh release download history --pattern river.tar.gz --output - | tar -xz -C web/public/data
gh release download history --pattern river-far.tar.gz --output - | tar -xz -C work
python -m pipeline.known check                   # are the years right?
```

A year that is in the release is not done again. When a light was added or moved, upload the new list
(`gh release upload history work/{towns,lights,known}.json --clobber`) and start the workflow
again. It then makes every year again, because a new river needs all pictures.

### `history/years.json`

```json
{
  "made": "2026-12-26", "first": 2012, "years": [2012, 2013, 2014],
  "lights": [{"id": 236, "light": [14.76, 15.57, 16.89], "nights": [23, 26, 20], "since": "before 2012", "slowly": false}]
}
```

`years` are the years that were joined. `light` and `nights` have 15 values, from 2012 to 2026
(three of them are shown): the middle of the clear weeks of a year, null when there are fewer than
nine, and how many there were. `since` is explained in [the
measurements](measurements.md#since-when-a-light-is-on): a year, `"before 2012"`, or null when the
pictures do not say. `slowly` is true when the place grew out of the dark step by step: `since` is
then the year it could be told from open land, and no year in which it "came on".

**A year in `since` is the middle of three.** The years failed their test, see [the
measurements](measurements.md#the-years-failed-their-test). Whoever shows them says "between 2014 and 2016"
for 2015, and never "since 2015". This holds for the rivers and the new lights too.

## In `web/public/data/`

| File | Made by | Content |
|---|---|---|
| `map/map.json`, `map/*.webp`, `map/tiles/*.webp` | `eras` | the amber and white map in three sharpnesses |
| `places.json` | `towns` | names, places and lights for the search |
| `spellings.json` | `towns` | their names in Kannada and Hindi, and older spellings. Load it when somebody starts to type |
| `river/<light>.webp`, `river/<light>.json` | `years` | one line of 48 cells a week since 2012, and which weeks were seen |
| `new-lights.json`, `daylight/<light>-*.webp` | `answers`, `daylight` | new lights with a proven name: the daily place |
| `changes.json` | `changes` | what became darker or brighter, and why |
| `wallpaper/phone.jpg`, `wallpaper/mac.jpg`, `wallpaper/small.jpg` | `lastnight` | last night's photo for a phone (1170 × 2532) and a computer (2560 × 1600), and the first one again for the website (780 × 1688) |
| `wallpaper/last-night.json` | `lastnight` | the facts about these photos |
| `wallpaper/mornings.json` | `morning` | when each photo of the last 60 mornings came |

### `towns.json` (in `work/`)

```json
{
  "made": "2026-12-26",
  "late": {"first": "2024-01-02", "last": "2026-04-21", "nights": 65},
  "next_light": 9391,
  "lights": [{"id": 7536, "x": 2023, "y": 5229, "light": 22.44, "before": 16.2, "places": [1269935],
              "lat": 15.2688, "lon": 76.3923, "state": "Karnataka", "name": "Hosapete", "yearly": false}],
  "places": [{"id": 1269935, "name": "Hosapete", "kannada": "ಹೊಸಪೇಟೆ", "hindi": "होसपेट", "other": ["Hospet"],
              "kind": "city", "state": "Karnataka", "lat": 15.2665, "lon": 76.3872, "people": 206167,
              "from": "owwo", "light": 7536}]
}
```

A light is the brightest spot of one or more places: `x` and `y` are its cell in the window `INDIA`,
`light` is the mean of the 9 × 9 cells around it, and `before` the same in 2012–14, on the scale of
today. Places whose boxes of 9 × 9 cells meet share one light. The first of them is the one that people
know best, and gives the light its name. `yearly` is true in the states and near the borders where no
light that goes out may be shown.

**The number of a light always means the same cell**, because the files of its river are named after
it. When the file is made again, a light keeps its number and its cell as long as this cell still has
90% of the light of the best one. Otherwise there is a new number, and the old one is never used
again: `next_light` is the first number that is free. Numbers from 100,000 upwards belong to
`lights.json`. A file with `"provisional": true` was made from a stand-in picture, and nobody keeps
its numbers.

**Which places are in it:** those with 5,000 or more people at GeoNames, and from OpenStreetMap all
towns, the seats of districts and subdistricts, places with 5,000 or more people, what Wikidata calls
a town, and villages that Wikidata knows and that have a Kannada or a Hindi name. Census towns that
only Wikidata has are in it too. A place that several sources have is in the list once. Quarters of
cities are left out.

**Where each field comes from.** `from` has one letter each for the name, the Kannada name, the Hindi
name and the position: `g` is GeoNames, `o` is OpenStreetMap, `w` is Wikidata, and `-` means that no
source has it.

| Field | Source |
|---|---|
| `id` | the number at GeoNames, or minus the number of its point on OpenStreetMap, or minus (10¹² + its number at Wikidata) |
| `name` | the spelling that most of the three sources use. A name that OpenStreetMap calls old is never taken |
| `kannada`, `hindi` | Wikidata, else OpenStreetMap. Never made up or translated by a program. A name in the wrong script, with a remark in brackets or with a quite different sound is left out |
| `other` | all other spellings of the three sources together |
| `kind`, `state` | OpenStreetMap. `kind` is empty when the place is not on the map |
| `lat`, `lon` | OpenStreetMap, else GeoNames, else Wikidata |
| `people` | GeoNames, else OpenStreetMap. 0 means that nobody knows, or that the number cannot be true |
| `light` | NASA |

OpenStreetMap is under the ODbL 1.0, GeoNames under CC BY 4.0, Wikidata under CC0. Files with names
or positions from OpenStreetMap have to be offered under the ODbL again. That is why `places.json` and
`spellings.json` carry `credit`, which the site shows, and `licence`, under which it offers both files.

### `lights.json` (in `work/`)

```json
{
  "made": "2026-12-26",
  "late": {"first": "2024-01-02", "last": "2026-04-21", "nights": 65},
  "next_light": 102794,
  "lights": [{"id": 100085, "x": 2303, "y": 5481, "lat": 14.1614, "lon": 77.6228, "light": 13.8, "before": 0.58,
              "state": "Andhra Pradesh", "town": "Dharmavaram", "km": 30,
              "near": [{"osm": "w541", "kind": "factory", "name": "KIA", "operator": "", "km": 0.0}]}]
}
```

A light is in the list when its box outshines all boxes that it meets, has 1.5 nW/cm²/sr or more, and
is more than 5 km from every place in `towns.json` and from the lights of those places. Numbers and
cells follow the same rule as those of towns: a number always means the same cell.

- `light` is the mean of the 9 × 9 cells now, `before` the same in 2012–14, on the scale of today.
- `town` is the nearest one with 50,000 or more people, `km` its distance.
- `near` has at most five sites of `osm/sites.json` whose edge is within 3 km, the nearest first. The
  nearest one is not always the one that shines.

Lights on closed land are not in it. Nobody has checked what the others are, and one of them may be a
site that no source marks. So **this file is never published**, and neither are the rivers of these
lights. Only lights that somebody has named go to the website.

### `daylight/` (in `work/`)

To find out what a light is, one has to see the place. `python -m pipeline.daylight --look` makes these
files for every light in `lights.json` that is now at least four times as bright as in 2012–14 and has 3
nW/cm²/sr or more:

| File | Content |
|---|---|
| `100085-before.webp`, `100085-after.webp` | 500 × 500 pixels of 10 metres, 5 km across, north at the top, the light in the middle |
| `100085.webp` | a sheet with both, and with the middle of today's picture, 2 km across |
| `100085.json` | what is known about the pictures. It is written last, so a light that has it is finished |
| `look.json` | all these notes in one file, and who has to be named under the pictures |

```json
{
  "id": 100085, "lat": 14.1614, "lon": 77.6228, "until": null,
  "before": {"date": "2016-01-10", "scene": "S2A_MSIL2A_20160110T051202_R019_T43PGR_20210530T080703", "hidden": 0.0, "haze": 0.0548},
  "after": {"date": "2026-02-06", "scene": "S2C_MSIL2A_20260206T051011_R019_T43PGR_20260206T101110", "hidden": 0.0, "haze": 0.036}
}
```

Look at the sheet before you name a light: does "before" show the work already? Then `work_seen` in
`answers/lights.json` says so.

`before` and `after` are null when no picture was clear. `hidden` is the share of the square under clouds
and their shadows, `haze` the light of its darkest cells ([how they are
chosen](measurements.md#what-a-place-looked-like-by-day)). `until` is the day before which "before" had to
be, null when nobody knew the year of the light.

The workflow `Daylight` makes them on GitHub's machines in about half an hour. The release `history` is its
store, as for the years:

```bash
gh workflow run daylight.yml
gh release download history --pattern daylight-sheets.tar --output - | tar -x -C work    # the sheets, 26 MB
gh release download history --pattern daylight.tar --output - | tar -x -C work           # the pictures, 34 MB
```

A light whose pictures are in the release is not done again. After a change of the rules for the choice,
delete both files from the release first. Load the pictures before you start `pipeline.answers`: for a light
without them it looks at about 35 scenes, and that is 6 MB.

Like `lights.json` these files are never published. They show places that nobody has checked. So the workflow
runs only in a private repository.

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

### `places.json` and `spellings.json`

```json
{
  "made": "2026-12-26",
  "late": {"first": "2024-01-02", "last": "2026-04-21", "nights": 65},
  "credit": "© OpenStreetMap contributors (ODbL 1.0), GeoNames (CC BY 4.0), Wikidata (CC0)",
  "licence": "ODbL 1.0, https://opendatacommons.org/licenses/odbl/1-0/",
  "match": "d00ecf9a",
  "states": ["Andaman and Nicobar Islands", "Andhra Pradesh"],
  "lights": [[15.269, 76.392, 22.44, "Hosapete"], null, [13.348, 74.784, 10.84, "Udupi", "Manipal", "Badagabettu"]],
  "state": [13, 13, 13, 13],
  "size": "6531",
  "from": "ooow"
}
```

A light stands at the position of its number: latitude, longitude, the light now, and the names of its
places, the best known one first. `null` is a number that is no longer used. Three decimals are at most an
eighth of a cell away from the middle of the light. With two, the ground of a town and its river below did
not fit to each other.

`state` has one entry for every place, in the order of the names in `lights`: a position in `states`.
`size` has one digit for every place in the same order, for its people: 0 is fewer than 5,000 or unknown, and
1 to 9 begin at 5,000, 10,000, 20,000, 50,000, 100,000, 200,000, 500,000, a million and three million. The
search shows large towns first. Brightness alone puts small places beside Delhi before Bengaluru, because
they share its light. `from` has one letter for every place in the same order, for the source of its name.

`spellings.json` is in the same order: `kannada` and `hindi` with one text for every place (empty when
no source has a name), `other` with a list of older and other spellings, and `from.kannada` and
`from.hindi` with the letters of the sources. Its `match` has to be the same as the one in
`places.json`. If it is not, the browser has an old copy of one of the two and must load both again.

Compare only letters when somebody searches, without spaces, dots and capitals. Spellings that differ
in nothing else are in the file once: "Srivijayapuram" stands for "Sri Vijaya Puram" too.

### `river/<light>.webp` and `river/<light>.json`

The picture is grey, 48 cells wide (west to east through the light, about 23 km) and 771 rows high:
one night a week, the first row on 24 January 2012. The grey steps are those of the map.

```json
{
  "made": "2026-12-26", "light": 236, "first": "2012-01-24", "step": 7, "weeks": 771, "yearly": false,
  "seen": "1101…",
  "years": {"first": 2012, "light": [14.76, 15.57, 16.89], "nights": [23, 26, 20]},
  "since": "before 2012", "slowly": false,
  "grown": {"state": "Karnataka", "more_than": 312, "of": 492}
}
```

`seen` has one letter for every row. 0 means that clouds hid the place or that the picture is
missing. The row then holds an older, typical value, never darkness, but nobody saw it: the website
shows mist there. `years`, `since` and `slowly` are those of `history/years.json`.

`yearly` is true for towns in Jammu and Kashmir, Ladakh, Sikkim, the north-east and near the borders with
other countries. All rows of a year are then the same, the middle of its clear weeks, so that nobody can
see when lights went out there for some days. A year with fewer than nine clear weeks has only 0 in `seen`.

`grown` says how many of the other towns in the state have grown less since 2012–14, counted in times and
not in amounts. It is missing for towns that are too dark (`light` under 1.3) and in states with 20 or
fewer towns. The site shows growth only like this. A number of its own would promise too much, see [the
measurements](measurements.md).

Drawn row by row the river flickers, because half of the weeks are gaps. This makes it readable:
take the middle of every clear week with the two clear weeks before and the two after it, blend
neighbouring weeks over about three weeks, and lay mist only over gaps of more than two weeks, in a
blue that no light has. A cell is amber up to 1.35 times its own light of 2012–14 and white from 2.6
times on, judged by the light of about half a year. Scale every river to its own brightest part, or
a small town stays grey. With one point of height for a week, the 15 years fit on the screen of a
phone.

### `new-lights.json`

New lights far from any town, for which somebody has found out what shines there.

```json
{
  "made": "2026-12-27",
  "credit": "Daytime pictures: contains modified Copernicus Sentinel data 2016, 2026",
  "lights": [{
    "id": 100085, "lat": 14.1614, "lon": 77.6228, "light": 13.8, "before": 0.58,
    "state": "Andhra Pradesh", "town": "Dharmavaram", "km": 30,
    "since": 2018, "slowly": false, "came": 2019, "land": "fields",
    "name": "Kia car factory", "choices": ["A cement works", "A car factory", "The offices of a state government", "A university"], "answer": 1,
    "about": "Kia builds cars here. The first ones for sale left the factory in August 2019.",
    "map": "https://www.openstreetmap.org/way/996559461",
    "sources": [{"publisher": "…", "date": "2019-08-08", "url": "https://…", "quote": "…"}],
    "day": {"across": 5.0, "before": {"file": "daylight/100085-before.webp", "date": "2016-01-10"},
            "after": {"file": "daylight/100085-after.webp", "date": "2026-02-06"}}
  }]
}
```

- Every light in it has a river as well, `river/<light>.webp` and `.json`.
- `since` and `slowly` are those of `history/years.json`. Only a place with a year in `since` was "dark in
  2012". When it is `"before 2012"` or null, the place "had little light in 2012". All lights in the file were
  chosen from those that are at least four times as bright as in 2012–14.
- `came` is the middle of the [three years in which most of the new light
  came](measurements.md#when-most-of-the-light-came), or null. At least one of `since` and `came` is a year, and
  each is the middle of three: "between 2017 and 2019" for 2018.
- `land` is what was there before: `fields`, `hill`, `forest`, `desert`, `coast`, `river` or `town`.
- `answer` is the position of the right one in `choices`. The wrong ones are the right ones of other lights. They
  are of three other kinds and have other words, and none of them is true here as well: not for a thing that the
  map has within 5 km, not for another light within 10 km, and not for what often stands beside such works, like
  a power station. The answers take turns over the days, so that none of them becomes known as the one that is
  never right. A light has the same four every day, until another light gets a name or loses it.
- `date` in a source is as exact as the source: a day, a month, a year, or an empty text.
- `day` has two daytime pictures from the satellites Sentinel-2, square, `across` km wide, with north at the
  top and the light in the middle. They are 5 km wide, and narrower where closed land lies beside the light: it
  must not be in a picture. When it is so near that less than 2.4 km would be left, the light is not on the
  website. `before` is missing when there is no clear one from the time before the light
  and before the building began. That is the time before the year in `since`, or else before the three years
  around `came`.
- The order is that of the days: the site shows one light a day, and starts again after the last one.
- The years in `credit` are those of the pictures. The law asks for this sentence wherever they are shown.

## `answers/lights.json`

What people have found out about the new lights. It is written by hand and is in git, so it holds only lights
whose name may be told.

```json
{
  "lights": [{
    "id": 100085, "order": 1,
    "name": "Kia car factory", "kind": "factory", "answer": "A car factory",
    "land": "fields", "about": "Kia builds cars here. The first ones for sale left the factory in August 2019.",
    "lat": 14.1617, "lon": 77.621, "map": "https://www.openstreetmap.org/way/996559461",
    "building_began": "2017-10", "opened": "2019-08",
    "sources": [{
      "publisher": "CarWale", "date": "2019-08-08", "url": "https://carwale.com/news/…",
      "quote": "Kia India commences mass production of the Seltos from Anantapur plant", "shows": ["name", "opened"]
    }]
  }]
}
```

| Field | Content |
|---|---|
| `id` | the number of the light in `lights.json` |
| `order` | its place in the row of days. Lights without one come last |
| `name` | what stands there, as people there call it, up to 45 letters |
| `kind` | one of the list `KINDS` in `pipeline/proof.py`. It decides which wrong answers fit, so two lights that could both be called "a factory" have the same one |
| `answer` | the right answer in the question, with "A", "An" or "The", up to 40 letters, and without the name in it |
| `land` | what was there before, see above |
| `about` | one or two plain sentences, up to 240 letters |
| `lat`, `lon`, `map` | the middle of the site, and a page that shows it on a map |
| `building_began`, `opened` | a year or a month, or null when no source says it. One of the two is needed |
| `work_seen` | may be missing. When a daytime picture shows the work already, although the light came later: the first day, month or year in which it was seen. Better the year than the day, because a picture from the week before shows the work too. The website then takes an older picture as "before", or none |
| `sources` | `publisher`, `date` (a day, a month, a year or null), `url`, the exact words as `quote` (from four words to 300 letters), and in `shows` the fields that it proves |

`python -m pipeline.answers check` says what is not proven, and `python -m pipeline.answers` leaves it out
of the website. Both end with exit code 1 when there is something. An answer needs:

- Sources from two publishers. Two names on one website are one publisher, and Wikipedia, Wikidata, Global Energy
  Monitor and OpenStreetMap do not count, because anybody can write there. The name and each of the two dates
  are shown by a source that counts.
- A light in `lights.json` that is at most 5 km from the middle of the site.
- A year that fits. The light may come up to three years before the opening, because people build at night too,
  but not before the building began, and at most one year after the opening. When no source knows the opening,
  it came at most three years after the building began. Either the first light has to fit (`since`, if it is a
  year) or most of the light (`came`, which may be a year later in both cases, because places grow). A light
  without any of the two cannot be asked about.
- No closed land, neither under the light nor under the site. The program does not say why a place is closed.

`python -m pipeline.answers check --pages` also opens every page, once and slowly, and looks for the quotes.
Spaces, quotation marks, hyphens and capitals may look different, every word has to be there, and a "…" stands
for at most 200 signs, such as other columns of a table. A page that does not open is reported, not guessed:
of 37 quotes about the twelve openings in `tests/known` 31 were found, and six pages do not answer programs.

The files of a light that loses its name leave the website with the next run.

### `osm/places.json`, `osm/sites.json`, `osm/states.json` and `osm/closed.json` (in `work/`)

All of them come from OpenStreetMap, `closed.json` also from Wikidata.

`sites.json` lists what can shine at night: `kind`, `name`, `operator`, `since` (the start date),
`wikidata`, `lat`, `lon`, `state`, `hectares` and `box` (west, south, east, north). An empty text means
that the map does not say. Sites on closed land and in closed states are not in it.

[The measurements](measurements.md#what-shines-outside-the-towns) say how many sites of each kind
really have light of their own.

`states.json` has the outlines of the states. They are never drawn: `pipeline.osm.state_of(lat, lon)`
asks them in which state a light is.

`closed.json` holds the areas that are never shown or named: military land, makers of weapons, prisons,
nuclear sites and space centres with 2 km around them, everything within 100 km of the land borders with Pakistan and China and within
25 km of those with Nepal, Bhutan, Bangladesh and Myanmar, and the states Jammu and Kashmir,
Ladakh, Sikkim and those of the north-east. It is never published, not even in parts. What no source
marks can be added to `osm/closed-by-hand.json`, which stays in `work/` too, as
`[{"why": "military land", "lat": 20.0, "lon": 80.0}]`. Run `osm` again afterwards.

Ask with `pipeline.osm.closed(lat, lon)`, which gives the reason, or nothing when the place may be
shown. For a town ask `closed(lat, lon, sites=False)`, because a town is not closed when there are
barracks in it. All towns can be searched, also those in closed states. No light of a town stands on
closed land, unless the town itself does.

### `wallpaper/last-night.json`

```json
{
  "made": "2026-12-26",
  "night": "2026-12-25",
  "morning": "2026-12-26",
  "seen": "2026-12-26T01:30",
  "satellites": ["NOAA20", "NOAA21"],
  "known": "2026-12-18",
  "cloud": 0.8,
  "moon": 0.97,
  "moonlit": true,
  "files": ["phone.jpg", "small.jpg", "mac.jpg"]
}
```

`morning` is the date that is written on the photo, and `seen` is about when the satellites passed, in
Indian time. `known` is the night of the corrected picture that says where there are lamps. `cloud`
is the share of the lit land between 8 and 31 N, 72 and 88 E that NASA's cloud mask calls cloudy. Thin
cloud counts too, and large towns shine through it. It is `null` when there is no mask. `moon` is the
lit part of the moon, and `moonlit` says whether its light was there: a half moon may have set before
the satellites came. `files` are the photos of this night. One that is missing there is older.

The files of a night are written together at the end, each beside the old one and then renamed. When
NASA's pictures are not complete yet, the old photo stays, it shows its own date, and the program ends
with exit code 3. On a night without moonlight that includes the pictures of the heat. Without them
nobody would see the clouds, and the towns below them would look dark. One of the two satellites is
enough. The photo is made from these layers of NASA's map server:

| Layer | Used for |
|---|---|
| `VIIRS_…_DayNightBand` | the light of the night, a few hours old, in greys that are stretched anew every night |
| `VIIRS_…_DayNightBand_At_Sensor_Radiance` | real light of the same night in America, which gives the meaning of the greys |
| `VIIRS_…_GapFilled_BRDF_Corrected_DayNightBand_Radiance` | where there are lamps, from the newest moonless night |
| `VIIRS_…_Brightness_Temp_BandI5_Night` | cold clouds, when there is no moonlight |
| `VIIRS_NOAA20_Clear_Sky_Confidence_Night` | the share under cloud, and where the warmth of the ground can be seen |

On a night without moonlight the last two are also asked for the nights 1, 2, 3, 5, 8 and 16 days before, to know
how warm the ground is below the clouds. Each of these is asked for only once, and one that does not come is
left out.

**Every morning** `.github/workflows/morning.yml` runs `python -m pipeline.morning` ([how it starts in
time](morning.md)). It puts each new photo on the branch `last-night` as soon as it is there, together with `last-night.json`
and `mornings.json`. From there `deploy.yml` takes these files to `last-night/` on the website. The branch holds nothing else and has no history, because a year of photos would
weigh 800 MB. `mornings.json` tells when each photo came, in Indian time:

```json
{"2026-12-27": {"phone.jpg": "06:21", "small.jpg": "06:21", "mac.jpg": "06:36"}}
```

## The release `site-data`

The website is built on a machine of GitHub, which gets the data from here. `python -m pipeline.publish` packs it
and puts it back, and [How the website goes online](publishing.md) has the commands.

| File | Content |
|---|---|
| `site-data.json` | the size and the hash of every archive |
| `data-map.tar.gz` | `map/` |
| `data-names.tar.gz` | `places.json` and `spellings.json` |
| `data-rivers.tar.gz` | the rivers of all lights in `places.json` |
| `data-new-lights.tar.gz` | `new-lights.json` with its rivers and daytime pictures. Missing until there are some |
| `website-2026-12-28-0631.tar.gz` | a finished website that passed the check. `deploy.yml` makes these and keeps three |

```json
{
  "made": "2026-12-27",
  "archives": {"data-names.tar.gz": {"files": 2, "bytes": 227368, "sha256": "ff8219f7…"}}
}
```

The names in the archives are those in `web/public/data/`, and the photos in `wallpaper/` are left out. The same
files always give the same archive, and nothing in it says who packed it or when. When an archive is not the
one in the list, or when the list does not name it, nothing is unpacked.

The rivers of all towns are too many for a slow connection. In the repository that has the release `history`, the
workflow `site-data.yml` packs them on a machine of GitHub, from its `river.tar.gz` and the names in `site-data`:

```bash
gh workflow run site-data.yml
```

A new kind of data only goes online after somebody has added it to `PARTS` in `pipeline/public.py`.
