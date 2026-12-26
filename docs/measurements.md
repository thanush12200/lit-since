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

- **Clouds.** Where the camera sees no ground, NASA repeats the last clear value without saying so.
  A value that is equal to an earlier night was not seen. In January that is about one night in
  six, from September to December one in four, in July and August about three in four.
- **The moon.** The correction is not perfect. In the four or five nights around a full moon, faint
  lights are lost and towns look dimmer than they are.
- **The angle.** The satellite looks at a town from a different side every night. The light of a
  whole region swings between about 60% and 145% of its normal value, in a rhythm of five nights.
- **Missing pictures.** Suomi NPP has nothing north of 20° N on most nights from 20 April to 5 June
  2019, and nothing around Bengaluru on 26 and 27 July 2023.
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

## Not every power cut can be seen

Aska in Odisha lost its supply in Cyclone Arnab. On the first clear night after it, 31 October
2026, two satellites show 80% and 83% of the town's normal light. That also happens on ordinary
nights.
