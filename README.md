# Lit Since

India at night, 2012 to today. When did the lights come on in your town?

NASA's weather satellites have photographed every town in India on every clear night since 2012.
This project turns those pictures into one map: amber was already lit in 2012, white came later.

It is being built. What works so far is the part that fetches the pictures and turns them into real
light.

## Run it

```bash
python3.13 -m venv .venv && .venv/bin/pip install -e '.[dev]'
.venv/bin/python -m pytest              # without the internet
.venv/bin/python -m pytest -m network   # asks NASA for one small picture
```

No account and no key is needed.

```bash
.venv/bin/python -m pipeline.eras       # the amber and white map: 134 nights of India, 12 of its neighbours
.venv/bin/python -m pipeline.preview    # draws the finished map files into work/eras/preview
```

The first run downloads about 5 GB, and NASA asks for patience: three pictures at a time.

- [What the pictures can and cannot show](docs/measurements.md)
- [Files](docs/data.md)

## Credits

Night pictures: NASA Global Imagery Browse Services (GIBS), part of NASA's Earth Science Data and
Information System. Code: MIT.
