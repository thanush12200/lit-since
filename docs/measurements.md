# What the pictures can and cannot show

Everything here was measured on NASA's own pictures in December 2026, most of it before the code was
written. The code follows these findings.

## The pictures

The light comes from the night camera (VIIRS) on three weather satellites. NASA removes the
moonlight and publishes one corrected picture per satellite and night.

| Satellite | Corrected pictures of India |
|---|---|
| Suomi NPP (`SNPP`) | 19 January 2012 to 1 November 2026. The satellite has stopped working |
| NOAA-20 (`NOAA20`) | since 5 January 2018 |
| NOAA-21 (`NOAA21`) | since 27 October 2026. Older dates are listed by the server, but empty |

- **One cell is 9/2048 of a degree, about 480 metres.** Ask for exactly these cells. At 240 cells
  per degree, a number that looks natural, the server doubles every 19th row and column.
- **Grey is not light.** Light in nW/cm²/sr is about 10^((grey − 0.5) / 159.3) − 1. A fall from
  grey 83 to 39 looks like half. It is a loss of about 70% of the light. NASA's own table is in
  `pipeline/grey_to_light.json`.
- **255 means "38.2 or more".** The centres of big cities are cut off there. Bengaluru cannot be
  compared with itself in the centre, only at its edge.
- **0 means no data**, and never darkness. The darkest real value is 7.
- The server answers "200 OK" for empty pictures too, so only the content counts.
- A night is named after its evening. The picture of 25 December was taken at about half past one
  on the 26th.

## What gets in the way

- **Clouds.** Where the camera sees no ground, NASA fills the gap without saying so. It does not
  repeat the last clear look: of 1,160 clear nights that were followed by a cloudy one, the cloudy
  night showed the same picture 5 times. It shows a typical value of the place, which stays exactly
  the same for many nights (in 85% of the cases it is that of the night before) and then moves a
  little. So a value that is equal to an earlier night was not seen, but a new value is no proof
  that it was. The filled value is about the normal light of a town, never darkness.
- **The moon.** The correction is not perfect. In the four or five nights around a full moon, faint
  lights are lost and towns look dimmer than they are: 87% of their normal light within a day of the
  full moon, as the middle of all lights, and about half or less for lights below 1.
- **The angle.** The satellite looks at a town from a different side every night. The light of a
  whole region swings between about 60% and 145% of its normal value, in a rhythm of five nights.
- **Missing pictures.** Suomi NPP has nothing north of 20° N on most nights from 20 April to 5 June
  2019, nothing in Bihar on most Tuesdays until 20 August, and nothing around Bengaluru on 26 and
  27 July 2023.
- **Growth.** Towns that did not grow also became about 16% brighter between 2020 and 2026 in this
  series. Two satellites on the same date differ by up to 20%. Growth is therefore never printed as
  a plain percentage.

## Rules that follow

- Turn grey into light first. Average and compare only after that.
- Use many nights. Three nights per period gave as much noise as change. How many are needed is shown
  below.
- A town is a box of 9 × 9 cells around the brightest spot within 3 km of its place on the map.
- One satellite alone reports 12 to 15 dark towns a night in India that are not dark. A change
  counts only when two satellites show it.
- Neighbours hide storms, because a whole district goes dark together. Compare a town with its
  neighbours, and a district with its own past.
- Do not say "every night". Say "every clear night".

## The two periods of the map

The amber and white map compares 2012–14 with 2024–26: moonless nights from 21 November to 30 April, all
from Suomi NPP, so that one camera saw both. The light of a cell is the mean of its nights without the
brightest and the darkest sixth.

**Festivals.** On Diwali, 13 November 2012, Punjab was 2.9 times and Bihar 1.7 times as bright as usual.
That is why the season starts on 21 November.

**How many nights.** The nights of each period are split into two halves. A cell that is bright now (1.3 or
more) counts as doubtful when one half calls it new (under 0.5 before) and the other half clearly does not
(0.8 or more before, or under 0.8 now). The doubtful share of the bright cells:

| Nights in 2012–14 and 2024–26 | Whole picture | Bihar | Tamil Nadu | North Karnataka |
|---|---|---|---|---|
| 18 and 18, middle value, two of them during festivals | 1.53% | 4.41% | 0.58% | 0.67% |
| 33 and 33, mean without the extremes | 0.26% | 1.77% | 0.02% | 0.17% |
| 69 and 65, mean without the extremes | 0.04% | 0.11% | 0.00% | 0.00% |

The last row splits the nights into odd and even ones. Two sets that were chosen by different rules and have
no night in common, 33 nights spread over the seasons and the other Tuesdays, agree as well: 0.03% of the
bright cells of the whole picture are doubtful, and 0.07% in Bihar.

Bihar needs the most nights for a real reason: many of its villages were lit on one night and dark on the
next in 2012–14. The boxes are 84.6–86.2 E, 25.5–26.5 N in Bihar, 77.5–79.5 E, 9–11.5 N in Tamil Nadu and
76–77.4 E, 14.8–15.8 N in Karnataka.

**Do not count "cells that were dark".** The share of bright cells that were dark in 2012–14 depends on what
is called dark, because many villages had just about that much light:

| Dark is under | Whole picture | Bihar | Tamil Nadu | North Karnataka |
|---|---|---|---|---|
| 0.4 | 4% | 30% | 1% | 1% |
| 0.5 | 11% | 54% | 5% | 3% |
| 0.6 | 20% | 69% | 15% | 8% |

Two traps made this number jump in earlier tests. With only three nights per period it comes out anywhere
between 8% and 29% in Tamil Nadu. And grey 29 means 0.4 to 0.5 in NASA's table, but 0.51 in the formula:
with the middle value of all nights, the table gives 65% in Bihar and the formula 44%.

**Count the new light instead.** This is the share of today's light that is more than the light of 2012–14,
cell by cell. It hardly depends on limits or nights. Any single year in place of a whole period moves it by
at most four points.

| | Whole picture | Bihar | Tamil Nadu | North Karnataka |
|---|---|---|---|---|
| As measured | 37% | 73% | 49% | 37% |
| After the correction below | 32% | 70% | 44% | 32% |

The whole picture also holds India's neighbours and the sea, so its 32% is not the share of India. Cut at
the borders, and after the correction, it is this:

| India | Bihar | Karnataka | Tamil Nadu |
|---|---|---|---|
| 40% | 69% | 40% | 43% |

Two things to know before one of these numbers is printed. Values that NASA filled in under clouds count as
looks here. Without them (see "Was it seen?" below) the boxes have 68% in Bihar, 40% in Tamil Nadu and 30%
in north Karnataka, and the two halves of the nights still agree: 0.26%, 0.09% and 0.02% are doubtful. And
the measure is not zero where nothing was built. In the eight cities below, which did not grow, 5% (Nagoya)
to 19% (Seoul) of the light counts as new.

**Places that did not grow.** Many old cities in rich countries look brighter in 2024–26 too. This is the
middle ratio of the cells within 60 km that had between 2 and 34, in the same nights:

| Osaka | Nagoya | Fukuoka | Madrid | Seville | Atlanta | Seoul | Taichung |
|---|---|---|---|---|---|---|---|
| 1.13 | 0.98 | 1.00 | 1.03 | 1.20 | 1.11 | 1.42 | 1.33 |

The map multiplies the light of 2012–14 by the middle of these eight, 1.12, before it compares the two
periods. In fast-growing Phoenix, Miami, Perth and Houston the ratio is 1.2 to 1.6. The camera itself shows
no drift: ground without lamps reads about the same in both periods (Tibet 0.28 and 0.25, the Bay of Bengal
0.14 and 0.13, the Thar desert 0.29 and 0.35). New suburbs and new kinds of lamps change old cities too, so
the factor is known to about 0.1. That is little beside the growth in India: the light of the box in Bihar
grew 3.6 times, in Tamil Nadu 2.0 times and in north Karnataka 1.5 times.

## Whose light is it?

Some positions of towns are wrong by a few kilometres, and many small towns lie on the slope of a large
one. The brightest box within 3 km is then the light of a neighbour. So `pipeline/spots.py` looks
further: when the light still rises beyond the 3 km, and another place lives nearer to its top, it is
the light of that place. The town then gets the brightest top near it, or the box where it stands.

This was tested on 1,803 bright towns that had no part in choosing the rule. Each was moved in a random
direction, and we looked whether it still found its own light, or that of another town:

| Position wrong by | Brightest box: own, another's | With this rule: own, another's |
|---|---|---|
| 0 km | 100%, 0.0% | 99.5%, 0.1% |
| 2 km | 97.9%, 0.4% | 97.4%, 0.1% |
| 3 km | 95.7%, 0.8% | 93.0%, 0.8% |
| 4 km | 91.1%, 2.4% | 88.3%, 1.0% |
| 6 km | 63.0%, 5.0% | 59.5%, 3.2% |

The rule more often finds nothing, and less often something wrong. The others got a spot between the
towns or a dark one.

Of the 11,702 places in `towns.json`, 1,779 are too dark to follow through the years: their light is
under 1.3 nW/cm²/sr. Of the 2,831 places with more than 20,000 people it is 24.

Places whose boxes meet share the light of the brightest one. So 515 of the 9,846 places that have some
light of their own show more than one and a half times of it.

When the picture was made from quite other nights, one a week in 2025, 98% of the 9,374 lights kept
their cell and their number.

## What shines outside the towns

Not everything on the map has lamps. The table says how many sites of each kind have light of their own,
at least 1 nW/cm²/sr more than the land around them. Only sites more than 8 km from the next town were
counted, at most 1,500 of a kind. Of 1,500 random points in the same land 2% have so much light.

| Kind | Share | Kind | Share |
|---|---|---|---|
| refinery (only 9) | 100% | toll plaza | 46% |
| factory | 79% | power station | 43% |
| oil and gas (only 9) | 78% | airport | 39% |
| construction site | 67% | place of worship | 35% |
| industrial area | 65% | substation | 32% |
| steel works (only 25) | 64% | mine | 29% |
| harbour (only 27) | 63% | quarry | 16% |
| railway yard | 62% | solar park | 16% |
| cement works | 56% | dam | 4% |
| university | 55% | wind park | 1% |
| stadium | 54% | | |

So the nearest site on the map is not always the one that shines. A dam or a wind park is never a good
answer when anything else stands near.

## One night a week

The history of a town uses one picture a week, the Tuesdays from 24 January 2012 to 27 October 2026.
On 15 of these 771 nights NASA's picture of India is empty, on 4 nights in spring 2014 nearly empty,
and one more has no temperature (see below). Bihar misses 17 others, most of them in the summer of
2019. The numbers here are from the two full years 2013 and 2025 and the 5,126 lights of
`towns.json`.

**Was it seen?** NASA also publishes the temperature of the ground at night. It comes from the same
pass of the same satellite and exists only where the sky was clear. A town counts as seen when there
is a temperature over at least half of its 9 × 9 cells. This was checked with nightly pictures of
190 lights: Karnataka in autumn 2016, Bihar in the winter fog of 2013, Tamil Nadu in the wet autumn
of 2015. A filled value gives itself away because the same value comes back on another night. That
happened in 0.6 to 1.3% of the boxes called "seen". The price is that 20 to 35% of the values that
never came back are not counted, most of them from partly cloudy nights. Comparing a picture with
the three weeks before it is not enough: 22 to 30% of the boxes that this calls "seen" were filled.
There is no temperature over water, so the picture of a year is empty there.

On one night, about three of four towns are seen from December to March, four of ten in October and
one of ten in July and August. In a year a town is seen in 28 (2013) and 25 weeks (2025), as the
middle of all towns. Fewer than nine weeks remained for 18 and 16 of the 5,126 lights, in the hills
of Tamil Nadu, Kerala and Arunachal Pradesh.

**The weeks around the full moon stay in.** Without them, two thirds of the lights in Tamil Nadu had
fewer than nine weeks in 2013. With them, the light of a year is 1% lower for lights above 4, up to
8% lower between 1 and 4, and 15 to 21% lower below 1, by the same share in both years. In return
it is steadier: two halves of the same year differ by 7.0% instead of 10.4% (2013) and by
4.4% instead of 7.2% (2025).

**The angle.** The light of a whole region (2 × 2 degrees) swings between 69% and 147% of its normal
value in 2013 and between 75% and 128% in 2025, in nine of ten moonless weeks. Most of this is the
angle: the level of a week agrees with that of three weeks before (correlation 0.62 to 0.67), but
not with that of one or two weeks before (at most 0.17), and 21 nights are four turns of the
five-night rhythm. One town in one week lies between 61% and 157% (2013), or 73% and 137% (2025).
The middle of the clear weeks from five before to five after lies between 71% and 131%, or 80% and
119%.

**The river shows the weeks as they are.** Dividing by the towns around would take away a good part
of the swing, but also every storm that darkens a whole district. Drawn as it is, every second row
is a gap and the picture flickers. It becomes readable when each row is drawn as the middle of the
clear weeks around it, and mist is left for gaps of more than two weeks.

## Since when a light is on

The light of a year is the middle value of its clear weeks; a year with fewer than nine of them is
left out. A year is a **start** when three things are true:

- The place was dark before it: no earlier year had 1.5 or more, or the light had gone out again.
- It has at least three times the light of the three years before it (their middle value, and never
  counted as less than 0.5, because open land has 0.2 to 0.7).
- The light stays: every later year has at least twice the light from before. One dark year is
  forgiven when the light had been on for two years. Two in a row are the end, and a later start
  counts.

The first start is the answer. A place that grew out of the dark step by step has no start: it gets
the first year of at least 1.5 from which the light stays above 1.0, with the note that it came
slowly. A place without either is "before 2012" when it was never as dark as open land (below 0.75)
in its first three years. In every other case the answer is nothing.

Three rules keep the answer from saying too much:

- A place that had 1.5 or more in 2012 never gets a later year, however much it grew since or however
  dim it was for a while. It is "before 2012", or nothing if it went out for two years.
- There is no year when the one before it was not seen: the light may have come on then.
- No later year can confirm a start in the last one. So it must be twice as bright as any other start.

The rule compares a place with itself. A new factory beside a bright town is "before 2012" when the
glow of the town was already there and the factory did not triple it. Faint places that had about
0.8 in 2012 can fall on either side, so the light of all years belongs beside the answer.

With all 15 years, 82 of 111 lights around Ballari and Anantapur and in north Bihar are "before
2012", 7 have a start, 21 came slowly and one is as dark as open land. The car factory near
Penukonda had 0.6 until 2017, 3.3 in 2018 while it was built, 8.8 in 2019 when it opened, and 13
today: the answer is 2018. Mahua in Bihar had 0.5 in 2012, 0.9 in 2014, 2.0 in 2015 and has 4.5
today: 2015.

### The years failed their test

Before the history was made, eleven openings with a known date were chosen by fixed rules (see
`tests/known`). Nine of them had to get the right year, one year off at most. **Only six did.**

| Place | Being built from | Opened | Answer | |
|---|---|---|---|---|
| Scooter factory, Vithalapur | 2014 | 2016 | 2015 | right |
| Government offices, Velagapudi | 2016 | 2016 | 2016 | right |
| University, Neerukonda | 2016 | 2017 | 2017, slowly | right |
| Coal mine, Dulanga | 2018 | 2018 | 2019 | right |
| Locomotive factory, Marhaura | 2016 | 2018 | 2017 | right |
| Cement works, Sotipura | 2021 | 2022 | 2022 | right |
| Port, Tuna Tekra | 2013 | 2015 | 2013 | wrong, lit while it was built |
| Cement works, Gothra | 2021 | 2024 | 2022 | wrong, lit while it was built |
| Tyre factory, Kannanthangal | 2018 | 2020 | before 2012 | wrong, there was some light already |
| Cement works, Madhavgarh | 2022 | 2023 | before 2012 | wrong, there was some light already |
| Cement works, Godapiasal | 2011 | 2014 | before 2012 | wrong, 1.6 in 2012 and 5.7 in 2013 |

The three wild places had no year, and the three old towns were "before 2012", as they should be.

What was to happen in this case had been written down as well: **the website never names one year. It
names three, the year before the answer, the answer and the year after it.** All eight openings that got a
year were lit between the start of building and one year after the opening. So the light tells when
people began to work at a place, and that can be years before it opens. A date of opening may only
come from a source.

Of the 9,374 lights of towns, 6,228 were on before 2012, 117 have a year, 1,133 came slowly, and for 1,896
the pictures do not say.

### When most of the light came

Some villages shine a little at many places where something large was built later. Such a place is
"before 2012", and that says nothing about what came. So the new lights far from any town have a second
year, `came` in `pipeline/years.py`: the middle of the three years in which most of the new light came. It is
the first year with more than half of what was added between 2012–14 and today (the middle value of three
years at both ends), if the light stayed, and if more than half of it was really added in these three years.
Otherwise it is the year before or after, or none. A place needs twice the light of 2012–14, and one that
grew evenly has no such year.

Of the 290 bright new lights 79 have no year in which they came on. For 67 of these 79 there is a year in
which most of their light came. The 76 lights that came on quickly show that both years mean the
same thing there: they are equal for 43 of them, and `came` is a year later for 16 more, because such places
keep growing.

## What a place looked like by day

Whoever finds out what a light is has to see the place, and the website shows it too: before the light came,
and today. The pictures come from the satellites Sentinel-2, with cells of 10 metres. On 27 December 2026 two
pictures were chosen for each of the 290 bright new lights, out of 10,132 looks at their squares of 5 km.

- **Pictures of India begin in October 2015.** The first one of Penukonda that Microsoft's Planetary Computer
  has is of 2 October 2015, and there are 56 until the end of 2016. Earth Search, another open archive, has
  none of them. A place that was built before the winter of 2015/16 has only the picture of today.
- **Landsat 8 does not fill the gap.** It has seen India since 2013, but its cells are 30 metres wide. Beside
  Sentinel-2, as wide as a phone, it looks out of focus, and single fields disappear.
- **Clouds are counted in the square, not in the scene.** The makers of the data say of every cell of 20 metres
  whether it is a cloud or a shadow. Some clouds are missed: in 28 of 7,862 looks with less than 1% of cloud, the
  bright cells sent back far more blue light than usual at that place. The one that was opened showed small clouds
  everywhere. Bright roofs, sand and surf are hardly ever taken for clouds today: only at 3 of 290 places more than
  0.1% of the square seems to be hidden on most clear days. In the first three winters it was so at 58 of the 144
  places with four clear days or more.
- **The kinds of ground must not be averaged.** They are numbers: 2 is dark ground, 3 is the shadow of a cloud, 4
  are plants. For a smaller picture the server sends the mean of several cells, and dark ground beside plants
  becomes a shadow. In cells of 40 metres more than 0.2% of the square seemed to be hidden in 756 of 6,174 looks
  without any cloud, and nearly 8% in the worst one. So the program asks for cells of 20 metres. After this repair
  143 of the 290 lights had another picture before or after, 209 pictures in all. Compared by eye, 60 of them are
  clearer than the ones they replaced, 18 are duller and 131 are as good.
- **In the first winter the list of scenes promises too much.** 519 of 1,798 looks from the winter of 2015/16 had no
  data for the square, although the list said that the scene holds it. Then the next scene of the same two weeks
  is looked at as well.
- **Haze shows in the darkest cells.** Woods and water send back 1 to 3% of the light in clear air. Haze makes
  them brighter and bluer. In a desert nothing is dark, so a picture is only compared with the clearest one of
  its own time. In the chosen pictures of today it is 2% (the middle of all), in the old ones 3%. A thin veil over
  one part of the square is not noticed, because the darkest cells lie in the other part.
- **Mist takes the contrast away**, also where the dark cells stay dark. A picture with less than 90% of the
  usual contrast of its place counts as flat. When this rule was added, eight lights got other pictures. Compared
  by eye, five got better, two got worse and one stayed the same.
- **The clearest picture is not the best one.** In a trial haze counted a quarter more, and 30 other lights got
  other pictures. Of 16 that were compared by eye, five were better, seven worse and four the same: a later
  winter shows more of the work, and another month shows other fields. So haze counts as before.
- **No program sees that the work has begun.** On one of the old pictures the ground was cleared already, two
  years before the light came. The person who names a light has to look, and can write it down as `work_seen`.
- **At the edge of a zone the next one has to be asked too.** The scenes lie on flat maps, one for each strip of
  6 degrees, and their tiles can end some km before the strip does, at 72, 78, 84 or 90° E. In the first trial
  3 of 40 places seemed to have no picture for this reason. 36 of the 290 lights are within 35 km of an edge.

**What came out.** All 290 lights have both pictures. 224 of the old ones are from the winter of 2015/16, 62
from the next one, and 4 are younger because there was always cloud or haze before. In 248 pairs the two days
are at most two weeks of the year apart, in 6 pairs more than a month. The old picture is really older than
the light for 250 lights: for 184 of the 211 with a year since when they are on, and for 66 of the 67 where only
the three years are known in which most of the light came. A picture has 57 KB on average. Four machines of
GitHub needed 29 minutes for all of them.

## The pictures of last night

The corrected pictures come days later. The photo of last night is made from the quick ones. On the
afternoon of 26 December 2026 the newest of them on the map server were one and two hours old, and the
newest pictures in real light five and six hours.

- **The greys of a quick picture can be read as light.** NASA stretches them anew every night, but with
  one rule for the whole Earth. America is photographed about twelve hours before India on the same
  date, and by the morning its real light is on the server too. There the light behind each grey can be
  read. On eight nights the same rule was found in the Far East, up to grey 250. Above that it differs
  by up to 40% on moonless nights.
- **The middle grey says whether the moon was up.** Grey 128 stands for 13 nW/cm²/sr under a full moon
  and for 0.25 without moonlight. The phase does not tell: on 29 November 2026 the moon was 73% lit and
  shone (2.25), on 18 December it was 71% lit and had set (0.25).
- **The edge of a pass can be calculated.** A satellite sees India in two or three strips, and light and
  heat jump where they meet. That line is a copy of the track over the ground. It moves 4.76° east every
  night and is back after 16 days, 227 orbits. With one starting place for each satellite, eight lines
  read from pictures of 2025 and 2026 lie within 0.5° of the calculation. The lines of NOAA-20 and
  NOAA-21 are half a strip apart, so one satellite always sees well what the other one sees at its edge.
- **Nights in June are too bright in the north.** From the end of May to the beginning of July the quick
  pictures have no data north of about 50° N, because the sun is not far enough below the horizon. On 21
  June 2026 one satellite filled 96% of the frame for the phone, and all of it south of 50° N. There
  the photo shows what the other satellite saw. Where both have nothing, far north of India, it goes on
  with the brightness around the gap. The last cells before the edge of the data are much too bright and
  are not used.
- **In June and July a strip ends where the sun is ten degrees below the horizon.** The next strip begins
  there, with another brightness and other clouds. In the pictures of 14, 21 and 29 June and 14 July 2026
  the sun stood within 0.6° of that at the ends of the strips of both satellites. So this line is calculated
  like the edge of a pass, and there the photo shows what the other satellite saw. The heat does not end there.
- **Clouds are found by their cold when there is no moon.** They are compared with the ground, whose warmth
  has to be known below the clouds too. A cloud is colder than the ground, so the warmest of six earlier
  nights, up to 16 days back, comes close to it. The clear places of tonight say how much warmer or colder
  the ground has become since. NASA's cloud mask sometimes calls a cold cloud clear, so only a place that was
  often clear may be much colder than the ground around it.
- **The ground of tonight alone leaves black holes in the clouds.** Both ways were tested on 18 pictures of
  ten moonless nights, against the ground that the 8 nights before and the 8 nights after show. With tonight
  alone 13% of the cloud had less than 40% of its strength, and with six earlier nights 2.6%. Both ways drew
  false cloud over 0.1% of the clear places. When the mask of tonight is missing, it is 0.3%, and 1.2% in the
  worst picture.
- **The coldest cells of a storm have no colour.** Nine of 20 pictures of the heat, from ten moonless nights,
  had 1 to 28 such cells, with about 185 K around them. They are taken to be as cold as the coldest cell
  beside them.
- **A lamp is drawn only where a satellite saw light.** Real light of the same passes, published hours
  later, was compared with the lamps in the photos of two nights that were not used to make the rules, 10
  and 21 December 2026. Where the known light is above 10 nW/cm²/sr, fewer than 0.1% of the lamps stood
  at a place with hardly more light than the ground around it. Between 3 and 10 it was 1 to 2%, and in
  villages below 3 about 6%.
- **Clouds hide towns, and the photo shows that.** In the photos of 24 nights every one of 40 large
  cities that lay under a clear sky can be found. In all it was 38 to 40 of them on 18 nights, and 27 in
  the worst one, with a cyclone over the land.
- **A corrected picture can still change.** The photo takes the places of the lamps from the newest
  complete one. That of 18 December 2026 was complete on the afternoon of 26 December, and in the evening
  8% of its cells were different. Over India no square of 10° had gained or lost more than 1.4% of its
  light, and no town had come or gone.

## Reporting changes by itself did not work well enough

The site was meant to say by itself when a town gets darker or brighter. The test was written down first:
find eight of ten known cyclones, two festivals and Christmas in the hills, and report at most one town a
night on 30 ordinary nights. The best rule found five cyclones, both festivals and two of four Christmases,
with 20 reports on the 30 nights. So the site does not report changes.

The clouds are the reason. By NASA's ground temperature only 388 of the 900 looks behind the reports on the
five cyclones had a clear sky. The others were filled values, which are close to the normal light of a town
and hide what the storm did to it.

## Not every power cut can be seen

Aska in Odisha lost its supply in Cyclone Arnab. On the first clear night after it, 31 October
2026, two satellites show 80% and 83% of the town's normal light. That also happens on ordinary
nights.
