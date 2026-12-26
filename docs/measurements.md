# What the pictures can and cannot show

Everything here was measured on NASA's own pictures in December 2026, before the code was written.
The code follows these findings.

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
- Use the middle value of many nights. Three nights per period gave as much noise as change. With
  18 moonless nights, two halves of the same period disagreed in at most 0.2% of the cells of north
  Karnataka.
- A town is a box of 9 × 9 cells around the brightest spot within 3 km of its place on the map.
- One satellite alone reports 12 to 15 dark towns a night in India that are not dark. A change
  counts only when two satellites show it.
- Neighbours hide storms, because a whole district goes dark together. Compare a town with its
  neighbours, and a district with its own past.
- Do not say "every night". Say "every clear night".

## Not every power cut can be seen

Aska in Odisha lost its supply in Cyclone Arnab. On the first clear night after it, 31 October
2026, two satellites show 80% and 83% of the town's normal light. That also happens on ordinary
nights.
