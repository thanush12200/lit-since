# Lit Since

India at night, 2012 to today. When did the lights come on in your town?

NASA's weather satellites have photographed every town in India on every clear night since 2012.
This project turns those pictures into one map: amber is the light of 2012–14, white is what was added since.

It is being built. The programs that make the map, the list of towns, the history and the photo of last
night work, and the website shows the globe. The search for a town is next.

## Run it

```bash
python3.13 -m venv .venv && .venv/bin/pip install -e '.[dev,osm,agent]'
.venv/bin/python -m pytest                  # without the internet
.venv/bin/python -m pytest -m network       # asks NASA for one small picture

.venv/bin/python -m pipeline.eras           # the amber and white map: 134 nights of India, 12 of its neighbours
.venv/bin/python -m pipeline.preview        # draws the finished map files into work/eras/preview
.venv/bin/python -m pipeline.osm            # towns, and sites that shine at night, from OpenStreetMap
.venv/bin/python -m pipeline.towns          # every town with its names and its light
.venv/bin/python -m pipeline.lights         # bright lights far from any town
.venv/bin/python -m pipeline.known          # 18 places whose year is known, to check the years of all others
.venv/bin/python -m pipeline.history 2013   # one year, one night a week
.venv/bin/python -m pipeline.years          # all years of every light, and since when it has been on
.venv/bin/python -m pipeline.daylight --look # what bright new lights look like by day, to find out what they are
.venv/bin/python -m pipeline.answers check  # is it proven what stands there? The names are in answers/lights.json
.venv/bin/python -m pipeline.answers        # the question of the day, with rivers and daytime pictures
.venv/bin/python -m pipeline.lastnight      # last night's photo for a lock screen, in web/public/data/wallpaper
.venv/bin/python -m pipeline.morning        # the same, and publishes it. Only GitHub runs this
.venv/bin/python -m pipeline.publish check web/dist  # may this website go online? Is anything missing?
```

No account and no key is needed. The first run of `eras` downloads about 5 GB, and NASA asks for
patience: three pictures at a time.

- [What the pictures can and cannot show](docs/measurements.md)
- [Files](docs/data.md)
- [The morning job, and why it has its own alarm clock](docs/morning.md)
- [How the website goes online, and how to take it back](docs/publishing.md)
- [The agent that finds out what a light is, and how it is judged](docs/agent.md)

## The website

A globe at night, drawn with WebGL2 and without a map library. For every pixel a ray meets the Earth,
finds its latitude and longitude there and reads the light. It needs Node 24.

```bash
cd web
npm ci
npm run dev                                                     # http://127.0.0.1:5173
npm test                                                        # the mathematics
npx playwright install chromium && npm run test:browser         # the page, with a map made up for the test
```

`npm run dev` shows the globe when the files of the map are in `web/public/data/map` (see
[Files](docs/data.md)). Without them, without WebGL2 or without JavaScript a still picture stays.
`npm run stills` takes that picture again. Do so when the map, the colours or the start position change.

| Address | Shows |
|---|---|
| `?view=down`, `?view=low` | other start positions: straight from above, and a low flight from the south |
| `?at=25.6,85.1,300` | a place, with 300 km across the shorter side of the window |
| `?film=2.5` | the opening, stopped after 2.5 seconds |
| `?fps` | how long the pictures take, their resolution and the name of the graphics chip |
| `?bench` | a flight of 20 seconds. The result is JSON, on the page and in `window.__bench` |

## Credits

Night pictures: NASA Global Imagery Browse Services (GIBS), part of NASA's Earth Science Data and
Information System.

Daytime pictures: contains modified Copernicus Sentinel data, from 2015 to today, cut out by Microsoft's
[Planetary Computer](https://planetarycomputer.microsoft.com/). The years of the pictures stand beside them
on the website, as the [legal notice](https://sentinels.copernicus.eu/documents/247904/690755/Sentinel_Data_Legal_Notice)
of the European Union asks.

Names and places: © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors, under the
[ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/), the extract by
[Geofabrik](https://download.geofabrik.de/asia/india.html); [GeoNames](https://www.geonames.org/),
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); [Wikidata](https://www.wikidata.org/),
CC0. The files `places.json` and `spellings.json` are offered under the ODbL 1.0 again.

What the agent looks things up in: also [Global Energy Monitor](https://globalenergymonitor.org/), under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); [OurAirports](https://ourairports.com/data/), public
domain; the applications on [PARIVESH](https://parivesh.nic.in/), collected by
[Vonter](https://github.com/Vonter/india-environmental-approvals) under the ODbL 1.0; and
[Wikipedia](https://en.wikipedia.org/), under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

The website and the date on the wallpaper are set in Anek Latin by The Anek Project Authors, under the
SIL Open Font License 1.1 ([text](web/public/licences/anek.txt)).

Code: MIT.
