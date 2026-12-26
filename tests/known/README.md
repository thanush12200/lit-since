# Places where the right year is known

The pipeline says in which year the light of a place came on. The places in
[openings.json](openings.json) test it, because their year is known from newspapers, companies and
public offices.

The rules below and the lists in [candidates.md](candidates.md) were written down first. Only then was
each candidate checked. No night picture, no light value and no result of this project was looked at.

## The test

```
python -m pipeline.known          before the history, so that it follows these places too
python -m pipeline.known check    afterwards
```

It is passed if the year is at most one year away from the opening for at least 8 of 10 openings. The
Kia factory does not count, because the rule for the year was tried on it before this list was made. With
the 11 others that means 9. Quiet places must get no year, old towns must come out as "before 2012".

The places only judge the pipeline. A rule that was changed after looking at them needs new places.

## Rules

A candidate stays only if all of this is true:

1. **New.** It was built on empty or farm land. There is no town and no older works within 3 km,
   because the pipeline takes the brightest spot within 3 km of a place.
2. **Far from cities.** It is at least 8 km from the edge of every city with more than 100,000 people
   (census of 2011).
3. **Awake at night.** It works or is guarded through the night. The satellites pass at about half
   past one. Solar parks, dams and roads are left out for this reason.
4. **Built quickly.** At most 30 months lie between the start of the main building work and the
   opening, because building sites are lit too. If a source gives only the year, the longest possible
   time counts.
5. **Opened from 2014 to 2024.**
6. **Two sources.** Two publishers that do not copy each other give the opening. At least one gives the
   start of the building work. The pages were read, not only found.
7. **On the map.** The position is that of the site itself, exact to about 1 km.
8. **Left out:** Jammu and Kashmir, Ladakh, the north-east, everything within 50 km of a land border,
   and everything military or nuclear.

If more candidates pass than are needed, years and kinds with few places are filled first, and after
that the order of the list decides. No kind may have more than a third of the openings.

Two more groups are a counter-test. In **quiet places**, forests and deserts where nothing was built,
no light may come on. **Old towns** must come out as "before 2012".

Three things were settled only while checking, in the same way for all candidates:

- Distances are measured on OpenStreetMap, to the nearest housing area of a town or city or to the
  nearest ground of a works. A town is what the map marks as a town, so villages do not count. A
  quarry is not a works.
- If the sources give only a plan, a decision or a building time, the earliest start that fits them is
  taken. This is so at Godapiasal, Tuna Tekra, Kannanthangal and Gothra.
- Madhavgarh is a doubtful case for rule 2. The first housing area of Ujjain is 8.3 km away, but
  single streets come to about 7 km. It stays, because it passes by the measure used for the others.

## The file

- `opened` is the month in which regular work began: the first products for sale, the first ship, the
  first visitors. If the ceremony was in another month, `note` says so. For old towns it is
  "before 2012", for quiet places `null`.
- `building_began` is the month in which the main building work began. The day of the foundation stone
  is used only if no source gives a better one.
- `lat` and `lon` are the middle of the site, and `map` is the page that shows it.
- `nearest_city` is the nearest city with more than 100,000 people, and `edge_km` the distance to its
  nearest housing area or named quarter on the map.
- `example` marks a place that does not count, and says why.
- `shows` says which of the two dates a quote proves. `date` is the day on which the page was published
  or last changed, `null` if the page does not say.

On 26 December 2026 every quote was found word for word on its page. A "…" stands for other columns of
a table.

## What is missing

Of 75 candidates in five lists 17 passed, and 12 were wanted. None of them opened in 2021, and the only
one of 2023 is the doubtful one at Madhavgarh. No opening lies in Punjab, Haryana, Uttar Pradesh,
Jharkhand, Chhattisgarh, Maharashtra, Telangana, Karnataka or Kerala. Of the 58 candidates that failed,
26 have no source that says when the building work began.

For the four cement works the second source is weaker than for the other places. The trade papers and the
company pages go back to the same notice of the company.

## Sources

Positions and distances: © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL.
Three of the works are not on the map. Their positions come from
[Climate TRACE](https://climatetrace.org/terms) (Gothra, CC BY 4.0), from a paper of the company
(Madhavgarh) and from Global Energy Monitor (Godapiasal, read in a search result, because the page itself
did not open). City populations: census of 2011, as listed on Wikipedia.
