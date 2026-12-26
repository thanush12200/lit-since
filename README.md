# Lit Since

India at night, 2012 to today. When did the lights come on in your town?

NASA's weather satellites have photographed every town in India on every clear night since 2012.
This project turns those pictures into one map: amber was already lit in 2012, white came later.

It is being built. The programs that make the map, the list of towns, the history and the photo of last
night work. The website is next.

## Run it

```bash
python3.13 -m venv .venv && .venv/bin/pip install -e '.[dev,osm]'
.venv/bin/python -m pytest                  # without the internet
.venv/bin/python -m pytest -m network       # asks NASA for one small picture

.venv/bin/python -m pipeline.eras           # the amber and white map: 134 nights of India, 12 of its neighbours
.venv/bin/python -m pipeline.preview        # draws the finished map files into work/eras/preview
.venv/bin/python -m pipeline.osm            # towns, and sites that shine at night, from OpenStreetMap
.venv/bin/python -m pipeline.towns          # every town with its names and its light
.venv/bin/python -m pipeline.history 2013   # one year, one night a week
.venv/bin/python -m pipeline.lastnight      # last night's photo for a lock screen, in web/public/data/wallpaper
```

No account and no key is needed. The first run of `eras` downloads about 5 GB, and NASA asks for
patience: three pictures at a time.

- [What the pictures can and cannot show](docs/measurements.md)
- [Files](docs/data.md)

## Credits

Night pictures: NASA Global Imagery Browse Services (GIBS), part of NASA's Earth Science Data and
Information System.

Names and places: © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, under the
[ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/), the extract by
[Geofabrik](https://download.geofabrik.de/asia/india.html); [GeoNames](https://www.geonames.org/),
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); [Wikidata](https://www.wikidata.org/),
CC0. The files `places.json` and `spellings.json` are offered under the ODbL 1.0 again.

The date on the wallpaper is set in Anek Latin by The Anek Project Authors, under the SIL Open Font
License (`pipeline/fonts/OFL.txt`).

Code: MIT.
