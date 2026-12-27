# The agent, and how it is judged

It has one job: say what a new light comes from. It gets the position of the light and the years in which it
came, nothing else. The code is in `agent/`.

It is not in use. First it has to beat two programs without a model, by a rule that was written before
anybody answered ([below](#the-test)). Until then the names on the website are the ones that two sources
prove (`answers/lights.json`).

## What it can look up

`agent/atlas.py` is one SQLite file with open data about all of India, made by `python -m agent.sources`:

| | From | Licence |
|---|---|---|
| Works, mines, power stations, airports, temples, toll plazas | OpenStreetMap | ODbL 1.0 |
| Expressways with their exits, national and state highways | OpenStreetMap | ODbL 1.0 |
| Coal, solar and water power, steel, cement, chemicals, with years | Global Energy Monitor | CC BY 4.0 |
| Airports and heliports | OurAirports | public domain |
| Villages with district and state | GeoNames | CC BY 4.0 |
| Who asked for permission to build since 2022 | PARIVESH, copied by Vonter | ODbL 1.0 |

Wikipedia is the only thing it asks live. It names nobody to write to, so each machine asks less than ten times a
minute, and it keeps every answer.

**No works and no other place near military land, a prison, a nuclear site or a land border is in the file,** as far as
OpenStreetMap and Wikidata mark such land. The tools refuse to say anything there, whoever asks. Roads and villages are
the ones of every map, without the villages that carry the name of barracks. Papers from the states where this project
shows nothing are left out, and so are papers that name private persons, as far as patterns find them.

Wikipedia writes about such places, too. An article whose title or first sentence speaks of one does not exist for the
tools, other sentences about them are left out, and what lies on closed land is dropped. That last check needs the list
of closed land, which `python -m pipeline.osm` makes and nobody publishes. GitHub's machines do not have it, so there
only the words are checked.

`agent/server.py` offers this as an MCP server with seven tools that only read: `around`, `roads`, `villages`,
`applications`, `articles`, `search`, `read`. Any AI program can use it, not only this agent:

```bash
.venv/bin/pip install -e '.[osm,agent]'
.venv/bin/python -m pipeline.osm     # downloads the map of India first, and makes the list of closed land
.venv/bin/python -m agent.sources    # makes work/atlas.db. The release `atlas` has one, too
.venv/bin/python -m agent.server     # talks over standard input and output
```

## How it works

1. The program looks up everything that needs nothing but the place: works, roads, applications, articles and
   villages. When there is nothing at all, it gives up without asking the model.
2. The model gets this as numbered records, each with its distance from the light. It thinks about them, and then it
   decides which of them brought the light. When it needs to know more, it searches Wikipedia or reads on in an
   article. It has twelve calls, and it ends with `finish` or `give_up`.
3. `finish` names the number of a record. Code checks the answer and gives it back when something is wrong:
   - Does the name stand in that record in one piece, as the name of the thing, of its owner or of the project? What
     the record tells about anything else is no name. So a made-up one cannot come through.
   - Is it within five km?
   - Is it more than a village or a town? The lights are far from towns, so these are only neighbours.
   - Does its year fit the years of the light? Who asked to build something new only after the light was there did
     not bring it. Who asked to change something had works there before.
   - May it be named at all?
4. What still fails at the end is no answer.

The model never sees or types a position. A page or a paper can try to give it orders. There is no tool that writes or
sends, and no word of a quoted text counts as a name, so the worst that such a text can do is to make it choose
a wrong record.

Every step is a span in the form that OpenTelemetry agreed on for language models: what was said, which tool was
called, what came back, how many tokens it cost. `work/traces.jsonl` keeps them.

The model is Nemotron 3.5 Bolt E4B from NVIDIA, an open one of 6 GB. It runs with llama.cpp on GitHub's own
machines (`agent/models.json`), needs no key and costs nothing. `.github/workflows/agent.yml` runs three rounds there,
by hand. Every answer is kept with the name of the model and a checksum over all that decides it: the code, the rules,
the atlas. Answers of two versions are never counted together.

The file names the build of llama.cpp for Linux on Intel and AMD processors. On such a computer it goes like this:

```bash
.venv/bin/python -m agent.round practice                            # the two programs without a model
.venv/bin/python -m agent.round practice --model bolt-e4b-thinks    # the agent, three rounds
.venv/bin/python -m agent.round practice --report                   # who was right how often
```

## How it got here

`agent/practice.json` has six places of our own that are not part of the test: five works, and hills with nothing on
them, where every name is wrong. This is what each version did, with the same model:

| | Right, of 5 | Wrong name | No answer |
|---|---|---|---|
| The model calls every tool itself, three rounds | 2, 2, 3 | 2, 2, 1 | 1, 1, 1 |
| The program looks things up, the model only decides, two rounds | 3, 5 | 0, 0 | 2, 0 |
| The same, and the model thinks first, one round | 5 | 0 | 0 |
| The same after a review, three rounds | 3, 3, 4 | 0, 0, 0 | 2, 2, 1 |
| The same, and a missing year is no reason to give up, three rounds | 5, 5, 5 | 0, 0, 0 | 0, 0, 0 |
| `careful`, a program without a model | 5 | 0 | 0 |

In the hills every version gave up in the end, as it should.

The first version went wrong in the search. Where only an application for a permission could help, it never looked for
one. It compared years and forgot the distance: it named a cement works 1.6 km away because the year fits, while the
light lies inside another one whose year fits too. In the empty hills it wanted to answer with an economic corridor in
another country, and the checks refused that. The model is good at judging what lies before it, and bad at planning a
search. So the program does the searching now.

One round says little. The version that thinks knew all five in its first one, and three or four of them in the next
three. It took the years of the light for something that has to be proven. So it looked for the opening of a factory
on Wikipedia, found nothing, and gave up, although the factory stood right there in its records. Now the instructions
say that most records have no year, and that a search that finds nothing says nothing against them.

Five places prove nothing. They are also easier than the test, because the atlas has the right record for each of them.
They only showed what to change next.

## The test

**Who competes**

- `nearest`: the nearest factory, mine, power station or airport on OpenStreetMap within three km.
- `careful`: the best that we could write without a model. It knows all lists and [how often things of a kind
  shine](measurements.md#what-shines-outside-the-towns), and it compares the years. It takes a road only at a
  toll plaza or an exit, or when nothing else is there.
- the agent, three rounds. The one in the middle counts.

**The places.** 60 of the lights whose name two sources prove, drawn once and by chance: 20 to learn from and 40 that
are asked once. The accepted names of each place are written down after the draw and before anybody is asked, by
somebody who has not seen the answer of any program.

**The rule.** The agent goes to work only when it has at least six more of the 40 right than *each* program, and
names no more wrong things than either. When the difference is six to nothing, chance explains it in 3 of 100
cases. If two tries with the 20 end with more than three wrong names, or with fewer than twelve right, the project ends
there. The results are published in every case.

**What this test cannot show**

- The person who wrote the rules of the programs and the instructions of the agent had read the proven answers
  of all lights before, also of the 40, and had seen what the two programs say about 55 of them. Nothing was
  changed after that because of what was seen there. What was still changed are mistakes that a reviewer found
  who had not seen these answers, and the instruction about missing years, because of the practice places.
- Lights that nobody could name are not in it. There the agent would be needed most, and there it may be worse.
- Two in five of the named lights are roads. That is why `careful` knows roads, although the first plan had only
  `nearest`.
