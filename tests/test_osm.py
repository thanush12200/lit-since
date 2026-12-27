"""The map in these tests is invented: a square country, its neighbours, and places that do not exist."""

import hashlib
import io
import json
from math import cos, radians

import pytest
import requests

osmium = pytest.importorskip("osmium", reason="needs the extra 'osm'")

from osmium.osm.mutable import Node, Relation, Way  # noqa: E402

from pipeline import osm  # noqa: E402
from pipeline.osm import closed, on_closed_land, outline, read, room, select, state_of  # noqa: E402

LAND = (70.0, 10.0, 90.0, 30.0)  # west, south, east, north of the invented country
PLAIN = (70.0, 10.0, 90.0, 28.0)  # the open state
HILLS = (70.0, 28.0, 90.0, 30.0)  # the state in the north, given the name of a closed one


class Map:
    """Collects nodes, ways and relations and writes them the way OpenStreetMap does: sorted."""

    def __init__(self):
        self.nodes, self.ways, self.relations = [], [], []

    def node(self, lat, lon, **tags):
        self.nodes.append(Node(id=len(self.nodes) + 1, location=(lon, lat), tags=named(tags)))
        return len(self.nodes)

    def way(self, *points, **tags):
        """Points are places, or the numbers of nodes that are there already."""
        nodes = [p if isinstance(p, int) else self.node(*p) for p in points]
        self.ways.append(Way(id=len(self.ways) + 1, nodes=nodes, tags=named(tags)))
        return len(self.ways)

    def square(self, lat, lon, km, **tags):
        """An area with sides of this many km, its middle at this place."""
        up, right = km / 2 / 111.2, km / 2 / (111.2 * cos(radians(lat)))
        first = self.node(lat - up, lon - right)
        rest = [(lat - up, lon + right), (lat + up, lon + right), (lat + up, lon - right)]
        return self.way(first, *rest, first, **tags)

    def relation(self, *members, **tags):
        self.relations.append(Relation(id=len(self.relations) + 1, members=list(members), tags=named(tags)))
        return len(self.relations)

    def save(self, path):
        with osmium.SimpleWriter(str(path), overwrite=True) as file:
            for thing in [*self.nodes, *self.ways, *self.relations]:
                file.add(thing)
        return path


def named(tags):
    """name__kn becomes name:kn, because Python does not allow a colon there."""
    return {key.replace("__", ":"): value for key, value in tags.items()}


def country(states=("Karnataka", "Sikkim"), eastern_end=LAND[2]):
    """A square country: Pakistan in the west, Nepal in the north, Bangladesh in the east, sea in the south.

    With another `eastern_end` the border with Bangladesh runs diagonally.
    """
    m = Map()
    west, south, east, north = LAND
    middle = PLAIN[3]
    corner = {}
    for name, place in {
        "sw": (south, west),
        "se": (south, east),
        "mw": (middle, west),
        "me": (middle, eastern_end),
        "nw": (north, west),
        "ne": (north, east),
    }.items():
        corner[name] = m.node(*place)
    coast = m.way(corner["sw"], corner["se"])
    west_plain, west_hills = m.way(corner["sw"], corner["mw"]), m.way(corner["mw"], corner["nw"])
    east_plain, east_hills = m.way(corner["se"], corner["me"]), m.way(corner["me"], corner["ne"])
    top, between = m.way(corner["nw"], corner["ne"]), m.way(corner["mw"], corner["me"])

    def area(name, level, *ways, **more):
        members = [("w", way, "outer") for way in ways]
        m.relation(*members, type="boundary", boundary="administrative", admin_level=level, name=name, **more)

    area("India", "2", coast, west_plain, west_hills, top, east_hills, east_plain)
    area("Pakistan", "2", west_plain, west_hills)
    area("Nepal", "2", top)
    area("Bangladesh", "2", east_plain, east_hills)
    outlines = {"plain": (coast, west_plain, between, east_plain), "hills": (between, west_hills, top, east_hills)}
    for (part, ways), name in zip(outlines.items(), states, strict=False):
        area(name, "4", *ways, **{"ISO3166-2": f"IN-{part}"})
    return m


@pytest.fixture
def build(tmp_path, monkeypatch):
    """Runs the program on an invented map and gives back its three files."""
    monkeypatch.setenv("LIT_WORK", str(tmp_path))
    monkeypatch.setattr(osm, "CLOSED_STATES", ("Sikkim",))
    monkeypatch.setattr(osm, "STATES", 2)

    def run(m, wikidata=()):
        monkeypatch.setattr(osm, "sensitive", lambda folder: list(wikidata))
        (tmp_path / "osm").mkdir(exist_ok=True)
        m.save(tmp_path / "osm" / osm.EXTRACT)
        osm.main()
        return {
            name: json.loads((tmp_path / "osm" / f"{name}.json").read_text())[key]
            for name, key in {"places": "places", "sites": "sites", "closed": "areas"}.items()
        }

    return run


# --- the download ---


class Shelf:
    """Answers like the download server: an address that moves to today's file, and a checksum."""

    def __init__(self, content, checksum):
        self.content, self.checksum, self.asked = content, checksum, []

    def head(self, url, **_):
        reply = requests.Response()
        reply.status_code, reply.url = 200, "https://example.org/india-261225.osm.pbf"
        return reply

    def get(self, url, **_):
        self.asked.append(url)
        reply = requests.Response()
        reply.status_code = 200
        reply.raw = io.BytesIO(f"{self.checksum}  file".encode() if url.endswith(".md5") else self.content)
        return reply


def test_the_extract_is_downloaded_once_and_only_kept_when_its_checksum_is_right(tmp_path):
    content = b"a map"
    good = Shelf(content, hashlib.md5(content).hexdigest())
    assert osm.extract(tmp_path, good).read_bytes() == content
    assert good.asked == ["https://example.org/india-261225.osm.pbf.md5", "https://example.org/india-261225.osm.pbf"]
    osm.extract(tmp_path, good)
    assert len(good.asked) == 2

    other = tmp_path / "other"
    with pytest.raises(OSError, match="md5"):
        osm.extract(other, Shelf(content, "0" * 32))
    assert list(other.iterdir()) == []


# --- reading ---


def test_only_what_is_needed_is_copied_together_with_its_points(tmp_path):
    m = Map()
    m.square(20, 80, 3, landuse="industrial", name="Mill Town Works")
    m.square(20, 81, 3, landuse="farmland", name="Green Fields")
    m.way((20, 80), (21, 80), highway="primary", name="Long Road")
    m.node(20.5, 80.5, place="town", name="Newtown")
    m.node(20.5, 80.6, amenity="bench")
    small = tmp_path / "small.osm.pbf"
    select(m.save(tmp_path / "big.osm.pbf"), small)
    things = {thing.tags["name"]: thing for thing in read(small)}
    assert set(things) == {"Mill Town Works", "Newtown"}
    assert things["Mill Town Works"].hectares == pytest.approx(900, rel=0.01)


def test_a_small_gap_in_a_border_is_closed_and_a_hole_stays_a_hole(tmp_path):
    ring = [(80.0, 20.0), (81.0, 20.0), (81.0, 21.0), (80.0, 21.0), (80.0, 20.05)]  # the last 5 km are missing
    hole = [(80.4, 20.4), (80.6, 20.4), (80.6, 20.6), (80.4, 20.6), (80.4, 20.4)]
    area = outline([ring[:3], ring[2:], hole])
    assert area.area == pytest.approx(1 - 0.04)

    far_open = outline([ring[:3]])
    assert far_open.area == 0


# --- places ---


def test_a_place_keeps_its_names_people_and_state(build):
    m = country()
    m.node(
        20.0,
        80.0,
        place="city",
        name="Hosanagar",
        name__en="Newcity",
        name__kn="ಹೊಸನಗರ",
        name__hi="होसनगर",
        old_name="Newpet;New Town",
        population="1,20,000",
        wikidata="Q1",
    )
    m.node(29.0, 80.0, place="village", name="Hilltop")
    m.node(20.0, 95.0, place="city", name="Abroad", population="900000")
    places = build(m)["places"]
    assert {p["name"] for p in places} == {"Hosanagar", "Hilltop"}
    town = next(p for p in places if p["name"] == "Hosanagar")
    assert town == {
        "osm": town["osm"],
        "kind": "city",
        "name": "Hosanagar",
        "english": "Newcity",
        "kannada": "ಹೊಸನಗರ",
        "hindi": "होसनगर",
        "other": ["Newpet", "New Town"],
        "old": ["Newpet", "New Town"],
        "people": 120000,
        "wikidata": "Q1",
        "state": "Karnataka",
        "lat": 20.0,
        "lon": 80.0,
    }
    assert next(p for p in places if p["name"] == "Hilltop")["state"] == "Sikkim"


def test_the_seat_of_a_district_or_subdistrict_is_marked(build):
    m = country()
    seat = m.node(20.0, 80.0, place="village", name="Seatpur")
    m.node(20.0, 80.5, place="village", name="Elsewhere")
    m.relation(("n", seat, "admin_centre"), boundary="administrative", admin_level="6", name="Seatpur")
    places = {p["name"]: p for p in build(m)["places"]}
    assert places["Seatpur"]["seat"] is True
    assert "seat" not in places["Elsewhere"]


def test_a_careless_edit_does_not_remove_a_town(build):
    m = country()
    m.node(20.0, 80.0, place="city", name__en="Onlyenglish", wikidata="Q1")  # its "name" was deleted
    monastery = m.node(20.0, 81.0, amenity="monastery", name="Seatpur")  # was a town before
    bus_stop = m.node(20.0, 82.0, highway="bus_stop", name="Oldtown", wikidata="Q2")
    park = m.node(20.0, 83.0, leisure="park", name="Central Park")
    for seat, district in ((monastery, "Seatpur"), (bus_stop, "Newdistrict"), (park, "Elsewhere")):
        m.relation(("n", seat, "admin_centre"), boundary="administrative", admin_level="5", name=district)
    places = {place["name"]: place["kind"] for place in build(m)["places"]}
    assert places == {"Onlyenglish": "city", "Seatpur": "town", "Oldtown": "town"}


# --- sites ---


def test_sites_have_a_kind_a_place_and_a_size(build):
    m = country()
    m.square(20.0, 80.0, 3, landuse="industrial", name="Star Steel", operator="Star", start_date="1999", wikidata="Q2")
    m.square(21.0, 80.0, 2, power="plant", plant__source="solar", name="Sun Park")
    m.square(22.0, 80.0, 1, landuse="quarry")
    m.way((23.0, 80.0), (23.0, 80.01), waterway="dam", name="Long Dam")
    sites = {s["kind"]: s for s in build(m)["sites"]}
    assert set(sites) == {"steel works", "solar park", "quarry", "dam"}
    steel = sites["steel works"]
    assert (steel["name"], steel["operator"], steel["since"], steel["wikidata"]) == ("Star Steel", "Star", "1999", "Q2")
    assert (steel["lat"], steel["lon"], steel["state"]) == (20.0, 80.0, "Karnataka")
    assert steel["hectares"] == pytest.approx(900, rel=0.01)
    west, south, east, north = steel["box"]
    assert (north - south) * 111.2 == pytest.approx(3, rel=0.01)
    assert west < 80 < east


def test_a_shed_a_shrine_and_a_village_transformer_are_too_small_to_shine(build):
    m = country()
    m.square(20.0, 80.0, 0.05, landuse="industrial", name="Shed")
    m.square(20.1, 80.0, 0.02, amenity="place_of_worship", name="Roadside Shrine")
    m.square(20.2, 80.0, 0.03, power="substation", voltage="11000", name="Transformer")
    m.square(20.3, 80.0, 0.03, power="substation", voltage="400000;220000", name="Big Substation")
    m.square(20.4, 80.0, 0.3, amenity="place_of_worship", name="Great Temple")
    assert {s["name"] for s in build(m)["sites"]} == {"Big Substation", "Great Temple"}


def test_booths_beside_each_other_are_one_toll_plaza_and_turbines_one_wind_park(build):
    m = country()
    for lane in range(6):
        m.node(20.0 + lane * 0.00005, 80.0, barrier="toll_booth", name="Highway Toll")
    m.node(20.5, 80.0, barrier="toll_booth")
    for x in range(4):
        for y in range(3):
            m.node(21.0 + x * 0.004, 80.0 + y * 0.004, power="generator", generator__source="wind")
    sites = build(m)["sites"]
    assert sorted(s["kind"] for s in sites) == ["toll plaza", "toll plaza", "wind park"]
    assert [s["name"] for s in sites if s["name"]] == ["Highway Toll"]


# --- closed areas ---


def test_states_borders_and_other_countries_are_closed(build):
    build(country())
    assert closed(29.0, 80.0) == "in Sikkim"
    assert closed(20.0, 95.0) == "outside India"
    assert closed(9.0, 80.0) == "outside India"
    assert closed(20.0, 70.9) == "within 100 km of the border with Pakistan"
    assert closed(20.0, 71.1) is None
    assert closed(27.5, 80.0) is None  # 278 km from Nepal, just outside the closed state
    assert closed(20.0, 89.8) == "within 25 km of the border with Bangladesh"
    assert closed(20.0, 89.5) is None
    assert closed(10.1, 80.0) is None  # the coast is not a land border


def test_the_open_border_with_nepal_closes_only_a_narrow_strip(build, monkeypatch):
    monkeypatch.setattr(osm, "CLOSED_STATES", ())
    build(country())
    assert closed(29.9, 80.0) == "within 25 km of the border with Nepal"
    assert closed(29.7, 80.0) is None


def test_a_place_far_from_a_slanting_border_is_open(build):
    build(country(eastern_end=82.0))
    assert closed(12.0, 83.0) is None  # the line passes 650 km to the east, and 700 km to the north
    assert closed(12.0, 89.0) == "within 25 km of the border with Bangladesh"


def test_a_harbour_just_off_the_coast_still_belongs_to_india(build):
    m = country()
    m.square(9.9, 80.0, 2, landuse="port", name="New Port")  # 11 km into the sea
    m.square(9.7, 80.0, 2, landuse="port", name="Foreign Port")  # 33 km
    sites = build(m)["sites"]
    assert [(site["name"], site["state"]) for site in sites] == [("New Port", "Karnataka")]
    assert closed(9.9, 80.0) is None
    assert closed(9.7, 80.0) == "outside India"


def test_what_stands_on_military_nuclear_or_prison_land_is_closed_and_a_little_around_it(build):
    m = country()
    m.square(20.0, 80.0, 2, landuse="military", name="Camp Nowhere")
    m.node(20.5, 80.0, amenity="prison", name="Gaol")
    m.square(21.0, 80.0, 2, power="plant", plant__source="nuclear", name="Plant X")
    build(m)
    assert closed(20.0, 80.0) == "military land"
    assert closed(20.0 + 2.5 / 111.2, 80.0) == "military land"  # 1.5 km from its fence
    assert closed(20.0 + 4 / 111.2, 80.0) is None
    assert closed(20.51, 80.0) == "a prison"
    assert closed(21.0, 80.0) == "a nuclear site"
    assert closed(20.0, 80.0, sites=False) is None  # a town is not closed because of the barracks in it
    assert closed(29.0, 80.0, sites=False) == "in Sikkim"
    assert on_closed_land(20.0, 80.0)
    assert not on_closed_land(20.0 + 1.5 / 111.2, 80.0)  # 500 m from its fence
    assert not on_closed_land(29.0, 80.0)  # a closed state, but nothing stands here


def test_a_picture_has_room_until_its_edge_or_its_corner_meets_closed_land(build):
    m = country()
    up, right = 1 / 111.2, 1 / (111.2 * cos(radians(20)))  # a kilometre
    m.square(20 + 3 * up, 80.0, 2, landuse="military")  # begins two km north of the first place
    m.square(20 - 2.4 * up, 82 + 2.4 * right, 1, landuse="military")  # its corner is 1.9 km away in both directions
    m.square(20.0, 84.0, 9, landuse="military")  # all around the third place
    m.square(20 + 1.5 * up, 86.0, 1, landuse="industrial", name="Ordinary Works")
    build(m)
    assert room(20.0, 80.0, 2.5) == pytest.approx(2.0, abs=0.03)
    assert room(20.0, 82.0, 2.5) == pytest.approx(1.9, abs=0.03)
    assert room(20.0, 80.0, 1.5) == 1.5  # nobody asked for more
    assert room(20.0, 84.0, 2.5) == 0
    assert room(20.0, 86.0, 2.5) == 2.5
    assert room(27.999, 80.0, 2.5) == 2.5  # a closed state is a rule about its lights, and nothing stands on the line


def test_the_long_sides_of_closed_land_count_and_not_only_its_corners(build):
    m = country()
    up, right = 1 / 111.2, 1 / (111.2 * cos(radians(20)))  # a kilometre
    m.square(20 + 6.5 * up, 80.0, 9, landuse="military")  # its side is two km north of the first place, and nine long
    m.square(20.0, 82 - 6.2 * right, 9, landuse="military")  # and here 1.7 km in the west
    first = m.node(20.0, 84 + 3 * right)
    m.way(first, (20 + 3 * up, 84 + 3 * right), (20 + 3 * up, 84.0), first, landuse="military")  # from the east to the north
    first = m.node(20.0, 86 - 3.4 * right)
    m.way(first, (20 + 3.4 * up, 86 - 3.4 * right), (20 + 3.4 * up, 86.0), first, landuse="military")  # and from the west
    m.way((20 + 1.2 * up, 88.0), (20 + 4 * up, 88.0), military="yes")  # a wall between two places
    build(m)
    assert room(20.0, 88.0, 2.5) == pytest.approx(1.2, abs=0.03)
    assert room(20 + 5.2 * up, 88.0, 2.5) == pytest.approx(1.2, abs=0.03)
    assert room(20.0, 80.0, 2.5) == pytest.approx(2.0, abs=0.03)
    assert room(20.0, 82.0, 2.5) == pytest.approx(1.7, abs=0.03)
    assert room(20.0, 84.0, 2.5) == pytest.approx(1.5, abs=0.03)
    assert room(20.0, 86.0, 2.5) == pytest.approx(1.7, abs=0.03)


def test_a_name_closes_a_place_that_nobody_tagged(build):
    m = country()
    m.square(20.0, 80.0, 2, landuse="industrial", name="Ordnance Factory Nowhere")
    m.square(21.0, 80.0, 2, landuse="residential", name="CRPF Camp")
    m.square(22.0, 80.0, 2, landuse="industrial", name="Uranium Mill")
    m.square(20.0, 85.0, 2, landuse="industrial", name="HAL Engine Works")
    m.square(22.0, 85.0, 2, landuse="industrial", name="Nowhere Shipbuilders")  # most yards build warships too
    m.square(21.0, 85.0, 2, landuse="industrial", name="Hal Village Mills")  # an ordinary word
    m.square(23.0, 80.0, 2, landuse="industrial", name="Farmyard Mills")  # has "army" in the middle of a word
    m.square(24.0, 80.0, 2, landuse="residential", name="Salvation Army Quarters")
    files = build(m)
    assert closed(20.0, 80.0) == closed(21.0, 80.0) == "military land"
    assert closed(22.0, 80.0) == "a nuclear site"
    assert closed(23.0, 80.0) is None
    assert closed(24.0, 80.0) is None
    assert closed(20.0, 85.0) == closed(22.0, 85.0) == "military land"
    assert closed(21.0, 85.0) is None
    assert {s["name"] for s in files["sites"]} == {"Farmyard Mills", "Hal Village Mills"}


@pytest.mark.parametrize(
    "name", ["Tata Advanced Systems Limited", "Nowhere Explosives", "ISRO Test Site", "Nowhere Space Centre", "Rocket Works"]
)
def test_makers_of_weapons_and_space_centres_are_closed(build, name):
    m = country()
    m.square(20.0, 80.0, 1, landuse="industrial", name=name)
    m.square(21.0, 80.0, 1, landuse="industrial", name="IndoSpace Logistics Park")
    assert [site["name"] for site in build(m)["sites"]] == ["IndoSpace Logistics Park"]
    assert closed(20.0, 80.0) is not None


def test_a_site_with_a_sensitive_name_is_not_listed_whatever_it_is(build):
    m = country()
    m.square(20.0, 80.0, 2, amenity="university", name="Naval School")
    m.square(21.0, 80.0, 2, leisure="stadium", name="Riverside Ground", operator="Indian Army")
    m.square(22.0, 80.0, 2, amenity="university", name="University of Nowhere")
    assert [site["name"] for site in build(m)["sites"]] == ["University of Nowhere"]


def test_what_only_wikidata_knows_is_closed_too(build):
    m = country()
    m.square(20.0, 80.0, 1, landuse="industrial", name="Inside the Cantonment")
    files = build(m, wikidata=[{"why": "military land", "lat": 20.0, "lon": 80.0}])
    assert closed(20.0 + 3.5 / 111.2, 80.0) == "military land"  # only its middle is known, not its size
    assert closed(20.0 + 5 / 111.2, 80.0) is None
    assert files["sites"] == []


def test_a_private_list_closes_what_no_source_marks(build, tmp_path):
    (tmp_path / "osm").mkdir()
    (tmp_path / "osm" / "closed-by-hand.json").write_text('[{"why": "a nuclear site", "lat": 20.0, "lon": 80.0}]')
    m = country()
    m.square(20.0, 80.0, 1, landuse="industrial", name="Ordinary Works")
    files = build(m)
    assert closed(20.0, 80.0) == "a nuclear site"
    assert files["sites"] == []


def test_nothing_closed_is_ever_listed_as_a_site(build):
    m = country()
    m.square(20.0, 80.0, 4, landuse="military")
    m.square(20.0, 80.0, 1, landuse="industrial", name="Inside the Fence")
    m.square(29.0, 80.0, 1, landuse="industrial", name="In the Hills")
    m.square(20.0, 70.5, 1, landuse="industrial", name="Near the Border")
    m.square(21.0, 80.0, 1, aeroway="aerodrome", military="airfield", name="Field")
    m.square(22.0, 80.0, 1, landuse="industrial", name="Open Works")
    assert [s["name"] for s in build(m)["sites"]] == ["Open Works"]


def test_every_place_on_land_has_a_state(build):
    build(country())
    assert state_of(20.0, 80.0) == state_of(27.9, 80.0) == "Karnataka"
    assert state_of(28.1, 80.0) == "Sikkim"
    assert state_of(9.9, 80.0) == state_of(20.0, 91.0) == ""


def test_the_program_stops_when_a_state_is_missing(build):
    with pytest.raises(ValueError, match="1 of 2 states"):
        build(country(states=("Karnataka",)))
    with pytest.raises(ValueError, match="Sikkim"):
        build(country(states=("Karnataka", "Kerala")))


def test_nobody_is_told_that_a_place_is_open_when_there_is_no_list(tmp_path, monkeypatch):
    monkeypatch.setenv("LIT_WORK", str(tmp_path))
    with pytest.raises(FileNotFoundError):
        closed(20.0, 80.0)
