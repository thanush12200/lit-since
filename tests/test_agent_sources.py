"""All works, companies and villages in these tests are invented."""

import csv
import json
import zipfile
from dataclasses import replace

import pytest

pytest.importorskip("openpyxl", reason="needs the extra 'agent'")
pytest.importorskip("osmium", reason="needs the extra 'osm'")

from openpyxl import Workbook
from test_osm import Map

from agent import sources
from agent.atlas import Atlas
from agent.sources import airports, applications, on_the_map, roads, villages, works


@pytest.fixture(autouse=True)
def open_country(monkeypatch):
    """In these tests only the south is closed."""
    monkeypatch.setattr(sources, "closed", lambda lat, lon: "military land" if lat < 10 else None)


# --- the map ---


def site(**more):
    here = {"osm": "w12", "kind": "steel works", "name": "Hill Steel", "operator": "Hill Ltd", "since": "", "wikidata": ""}
    return here | {"lat": 20.0, "lon": 80.0, "hectares": 40.0, "box": [79.9, 19.9, 80.1, 20.1], "state": "Odisha"} | more


def test_things_of_the_map_keep_their_place_and_get_a_link():
    assert list(on_the_map([site()])) == [
        {
            "source": "OpenStreetMap",
            "kind": "steel works",
            "name": "Hill Steel",
            "operator": "Hill Ltd",
            "since": None,
            "status": "",
            "hectares": 40.0,
            "link": "https://www.openstreetmap.org/way/12",
            "lat": 20.0,
            "lon": 80.0,
            "box": [79.9, 19.9, 80.1, 20.1],
        }
    ]


@pytest.mark.parametrize(
    ("written", "year"), [("2019-08", 2019), ("~2015", 2015), ("C19", None), ("", None), ("1200", None)]
)
def test_only_a_year_counts_as_a_beginning(written, year):
    assert next(on_the_map([site(since=written)]))["since"] == year


# --- the lists of Global Energy Monitor ---


def book(path, sheet, head, *rows, **more):
    """A file with this sheet, and more of them by their names."""
    made = Workbook()
    made.active.title = "About"
    made.active.append(["This list is CC BY 4.0"])
    for name, lines in ({sheet: (head, *rows)} | more).items():
        page = made.create_sheet(name)
        for row in lines:
            page.append(row)
    path.parent.mkdir(parents=True, exist_ok=True)
    made.save(path)
    return path


UNITS = ("Country/Area", "Plant name", "Unit name", "Status", "Start year", "Latitude", "Longitude", "Owner", "Wiki URL")


def units(tmp_path, *rows):
    return works(book(tmp_path / "coal.xlsx", "Units", UNITS, *rows), sources.LISTS["coal"])


def test_the_units_of_a_power_station_are_one_thing_that_began_with_the_first(tmp_path):
    page = "https://www.gem.wiki/Hill"
    first = ("India", "Hill power station", "Unit 1", "operating", 2016.0, 20.0, 80.0, "Hill Ltd [100%]", page)
    second = ("India", "Hill power station", "Unit 2", "construction", 2027.0, 20.0, 80.0, "Hill Ltd [100%]", page)
    assert list(units(tmp_path, second, first)) == [
        {
            "source": "Global Energy Monitor",
            "kind": "power station",
            "name": "Hill power station",
            "operator": "Hill Ltd",
            "since": 2016,
            "status": "operating",
            "hectares": 0,
            "link": page,
            "lat": 20.0,
            "lon": 80.0,
            "box": [80.0, 20.0, 80.0, 20.0],
        }
    ]


def test_works_do_not_open_when_a_later_part_of_them_is_planned(tmp_path):
    begun = ("India", "Hill power station", "Unit 2", "construction", 2014.0, 20.0, 80.0, "", "")
    running = ("India", "Hill power station", "Unit 1", "operating", 2016.0, 20.0, 80.0, "", "")
    (found,) = units(tmp_path, begun, running)
    assert (found["status"], found["since"]) == ("operating", 2016)
    (found,) = units(tmp_path, begun)
    assert (found["status"], found["since"]) == ("construction", 2014)


def test_works_with_the_same_name_in_another_place_are_another_thing(tmp_path):
    rows = [("India", "Hill power station", "Unit 1", "operating", 2016.0, lat, 80.0, "", "") for lat in (20.0, 21.0)]
    assert [one["lat"] for one in units(tmp_path, *rows)] == [20.0, 21.0]


STEEL = ("GEM plant ID", "Plant name (English)", "Country/area", "Coordinates", "Owner", "GEM wiki page", "Start date")
PARTS = ("GEM plant ID", "Plant name (English)", "Country/area", "Status", "Start date")


def steel(tmp_path, *parts):
    """One steel works with these parts: what they are and since when."""
    plant = ("P1", "Hill steel plant", "India", "20.5, 80.25", "Hill Ltd [100%]", "", 2030.0)
    rows = [("P1", "Hill steel plant", "India", *part) for part in parts]
    more = {"Plant capacities and status": (PARTS, *rows, ("P2", "Lost steel plant", "India", "operating", "2016"))}
    return list(works(book(tmp_path / "steel.xlsx", "Plant data", STEEL, plant, **more), sources.LISTS["steel"]))


def test_whether_steel_works_were_built_is_said_part_by_part_in_another_sheet(tmp_path):
    (found,) = steel(tmp_path, ("announced", "2029"), ("operating", "2019-05"), ("construction", "2018"))
    assert (found["name"], found["kind"], found["operator"]) == ("Hill steel plant", "steel works", "Hill Ltd")
    assert (found["status"], found["since"], found["lat"], found["lon"]) == ("operating", 2019, 20.5, 80.25)
    assert steel(tmp_path, ("announced", "2029"), ("cancelled", "2008")) == []
    (found,) = steel(tmp_path, ("operating", "unknown"))
    assert (found["status"], found["since"]) == ("operating", None)


def test_what_nobody_built_is_left_out_and_so_is_every_other_country(tmp_path):
    rows = [
        ("India", "Paper power station", "Unit 1", "cancelled", 2016, 20.0, 80.0, "", ""),
        ("India", "Hoped for power station", "Unit 1", "announced", 2030, 20.0, 80.0, "", ""),
        ("Nepal", "Foreign power station", "Unit 1", "operating", 2016, 28.0, 84.0, "", ""),
        ("India", "Lost power station", "Unit 1", "operating", 2016, None, None, "", ""),
    ]
    assert list(units(tmp_path, *rows)) == []


def test_works_whose_place_is_one_text_and_whose_year_is_unknown(tmp_path):
    head = (
        "Country/area",
        "Plant name (English)",
        "Operating status",
        "Start date",
        "Coordinates",
        "Owner (English)",
        "GEM wiki page",
    )
    row = ("India", "Hill cement plant", "operating", "unknown", "20.5, 80.25", "Hill Ltd [60.0%]; Dale Ltd [40.0%]", "")
    (found,) = works(book(tmp_path / "cement.xlsx", "Final data", head, row), sources.LISTS["cement"])
    assert (found["lat"], found["lon"], found["since"], found["operator"]) == (20.5, 80.25, None, "Hill Ltd; Dale Ltd")


def test_all_works_that_shine_most_have_a_list():
    kinds = {one.kind for one in sources.LISTS.values()}
    assert kinds == {"power station", "solar park", "cement works", "steel works", "factory"}


def test_a_list_that_changed_its_columns_is_an_error_and_not_an_empty_list(tmp_path):
    changed = book(tmp_path / "coal.xlsx", "Units", tuple(name.upper() for name in UNITS))
    with pytest.raises(ValueError, match="Plant name"):
        list(works(changed, sources.LISTS["coal"]))


# --- airports ---

AIRPORT = {
    "type": "small_airport",
    "name": "Hill Airstrip",
    "latitude_deg": "20.0",
    "longitude_deg": "80.0",
    "iso_country": "IN",
}
AIRPORT |= {"home_link": "", "wikipedia_link": "https://en.wikipedia.org/wiki/Hill"}


def table(path, *rows):
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, rows[0])
        writer.writeheader()
        writer.writerows(rows)
    return path


def test_airports_of_india_that_are_open(tmp_path):
    shut, abroad = AIRPORT | {"type": "closed"}, AIRPORT | {"iso_country": "NP"}
    pad = AIRPORT | {"type": "heliport", "name": "Hill Steel Helipad"}
    found = list(airports(table(tmp_path / "airports.csv", AIRPORT, shut, abroad, pad)))
    assert [(one["kind"], one["name"]) for one in found] == [
        ("airport", "Hill Airstrip"),
        ("heliport", "Hill Steel Helipad"),
    ]


# --- nothing closed ---


def test_closed_land_and_names_that_must_not_be_shown_never_get_in(tmp_path):
    places = [AIRPORT, AIRPORT | {"name": "Hill Air Force Station"}, AIRPORT | {"latitude_deg": "9.0"}]
    assert len(list(airports(table(tmp_path / "airports.csv", *places)))) == 1
    assert list(on_the_map([site(name="Hill Ordnance Factory"), site(operator="Indian Army"), site(lat=9.0)])) == []


def test_a_large_area_with_its_middle_on_closed_land_is_left_out(tmp_path):
    assert list(on_the_map([site(box=[77.9, 8.9, 78.5, 9.1])])) == []


# --- villages ---


def geonames(folder):
    def row(number, name, kind="PPL", place="P"):
        return "\t".join(
            map(str, [number, name, name, "", 20.8, 78.2, place, kind, "IN", "", 16, 499, "", "", 0, "", "", "", ""])
        )

    folder.mkdir()
    with zipfile.ZipFile(folder / "IN.zip", "w") as archive:
        lines = [row(1, "Virul"), row(2, "Old Virul", kind="PPLW"), row(3, "Virul Lake", place="H")]
        lines += [row(4, "Virul Cantonment"), row(5, "Ordnance Factory Virul")]
        archive.writestr("IN.txt", "\n".join(lines) + "\n")
    (folder / "admin1CodesASCII.txt").write_text("IN.16\tMaharashtra\tMaharashtra\t1\nNP.16\tElsewhere\tElsewhere\t2\n")
    (folder / "admin2Codes.txt").write_text("IN.16.499\tWardha\tWardha\t3\n")
    return folder


def test_villages_know_their_district_and_their_state(tmp_path):
    assert list(villages(geonames(tmp_path / "geonames"))) == [
        {"name": "Virul", "lat": 20.8, "lon": 78.2, "district": "Wardha", "state": "Maharashtra"}
    ]


# --- applications ---

PAPER = {
    "Proposal Number": "SIA/MH/IND/1/2023",
    "Application Date": "2023-01-02T15:45:25.550+00:00",
    "Project Name": "Hill Steel plant",
    "Project Description": "Steel plant\n at village  Virul",
    "State": "MAHARASHTRA",
    "District": "Wardha",
    "Project Land Requirement (Hectares)": "40.5",
    "Organization Name": "HILL STEEL PRIVATE LIMITED ",
    "proposal_url": "https://parivesh.nic.in/newupgrade/#/report/ec?proposalId=1",
}


def test_an_application_says_who_wants_to_build_what_and_where(tmp_path):
    assert list(applications(table(tmp_path / "Projects.csv", PAPER))) == [
        {
            "title": "Hill Steel plant",
            "text": "Hill Steel plant. Steel plant at village Virul",
            "company": "HILL STEEL PRIVATE LIMITED",
            "number": "SIA/MH/IND/1/2023",
            "date": "2023-01-02",
            "hectares": 40.5,
            "district": "Wardha",
            "state": "MAHARASHTRA",
            "link": "https://parivesh.nic.in/newupgrade/#/report/ec?proposalId=1",
        }
    ]


def test_private_persons_and_small_plots_are_left_out(tmp_path):
    person = PAPER | {"Organization Name": "RAMA KRISHNA"}
    small = PAPER | {"Project Land Requirement (Hectares)": "4.9"}
    secret = PAPER | {"Project Description": "Expansion of the ordnance factory"}
    maker = PAPER | {"Organization Name": "HILL EXPLOSIVES LIMITED"}
    assert list(applications(table(tmp_path / "Projects.csv", person, small, secret, maker))) == []


@pytest.mark.parametrize("state", ["ASSAM", "Jammu & Kashmir", "JAMMU AND KASHMIR ", "Arunachal Pradesh"])
def test_nothing_from_the_states_where_nothing_is_shown(tmp_path, state):
    assert list(applications(table(tmp_path / "Projects.csv", PAPER | {"State": state}))) == []


@pytest.mark.parametrize(
    "name", ["Virul Sand Block 5", "Mining of Bajri at Virul", "Morrum lease, Virul", "Wardha River Bed 2"]
)
def test_who_digs_sand_brings_no_light(tmp_path, name):
    assert list(applications(table(tmp_path / "Projects.csv", PAPER | {"Project Name": name}))) == []


@pytest.mark.parametrize(
    ("about", "kept"),
    [
        ("A lease of Smt. Asha Rao goes to the company.", False),
        ("Hill Steel, through Mr Ravi K. Rao.", False),
        ("Lease of Ravi Rao S/o Mohan Rao.", False),
        ("Hill Steel, Managing Partner: Sri R. Rao.", False),
        ("Hill Steel (Director - Ravi Mohan Rao).", False),
        ("Hill Steel (Managing Partner K.Mohanan) at Virul.", False),
        ("Hill Steel, Director : R. Mohan Rao.", False),
        ("Hill Steel Ltd. through Ravi Rao.", False),
        ("Hill Steel;Proponent: Shri Ravi Mohan Rao;", False),
        ("Hill Steel, Mg.D: Sri Ravi Rao. Quarry lease.", False),
        ("Hill Steel, Mg.Ptr: Sri.R.Mohan Rao.", False),
        ("Hill Steel, DIRECTOR: SRI RAVI RAO.", False),
        ("A lease granted to Sri. Ravi Rao for 20 years.", False),
        ("Stone Quarry of Sri. R. Mohan Rao, Virul.", False),
        ("Villas by Sri. Ravi Rao & Others, held by M/s. Hill Homes LLP.", False),
        ("Dale Co over 5 Ha., Sri. R Mohan Rao over 12 Ha.", False),
        ("Hill Steel Ltd. through E Auction Process.", True),
        ("Steel plant at Tehsil Sri Madhopur, and at Sri Virulpura of Wardha.", True),
        ("Steel plant in Sri Sathya Sai District.", True),
        ("Works of M/s. Shri Bajrang Metals.", True),
        ("School of the Shri Ram Mohan Education Society.", True),
        ("University of India, Nepal and Sri Lanka. Hill Campus.", True),
        ("By order S/O 3250 (E) and G.O. Ms. No. 60.", True),
        ("Office of the Director General of Mines Safety.", True),
        ("Works of Shri Bajrang Power and Ispat Ltd.", True),
    ],
)
def test_a_paper_that_names_a_private_person_is_left_out(tmp_path, about, kept):
    found = list(applications(table(tmp_path / "Projects.csv", PAPER | {"Project Description": about})))
    assert bool(found) == kept


def test_an_area_that_is_larger_than_any_works_was_given_in_another_unit(tmp_path):
    metres = PAPER | {"Project Land Requirement (Hectares)": "192753"}
    (found,) = applications(table(tmp_path / "Projects.csv", metres))
    assert found["hectares"] == 0


def test_a_name_that_is_repeated_in_the_description_is_said_once(tmp_path):
    same = PAPER | {"Project Description": "Hill Steel plant at village Virul"}
    (found,) = applications(table(tmp_path / "Projects.csv", same))
    assert found["text"] == "Hill Steel plant at village Virul"


# --- roads ---


def test_big_roads_toll_plazas_and_exits(tmp_path):
    m = Map()
    m.way((20, 80), (20, 80.1), highway="motorway", name="Hill Expressway", ref="ME 1")
    m.way((20, 80), (20.1, 80), highway="construction", construction="trunk", ref="NH 7")
    m.way((20, 80), (20, 79.9), highway="residential", name="Small Street")
    m.way((20, 80), (19.9, 80), highway="primary", ref="SH 3")
    m.node(20.05, 80.05, highway="motorway_junction", name="Virul Exit", ref="12")
    found = sorted(roads(m.save(tmp_path / "all.osm.pbf"), tmp_path / "roads.osm.pbf"), key=lambda one: one["kind"])
    assert [(one["kind"], one["name"], one["ref"], one["status"], len(one["points"])) for one in found] == [
        ("expressway", "Hill Expressway", "ME 1", "", 2),
        ("highway exit", "Virul Exit", "12", "", 2),
        ("national highway", "", "NH 7", "construction", 2),
        ("state highway", "", "SH 3", "", 2),
    ]


def test_the_large_map_is_read_only_once(tmp_path):
    m = Map()
    m.way((20, 80), (20, 80.1), highway="motorway", ref="ME 1")
    large, small = m.save(tmp_path / "all.osm.pbf"), tmp_path / "roads.osm.pbf"
    before = list(roads(large, small))
    large.unlink()
    assert list(roads(large, small)) == before


def test_a_road_has_no_more_corners_than_it_needs(tmp_path):
    m = Map()
    m.way(*[(20 + 0.00001 * (n % 2), 80 + 0.001 * n) for n in range(100)], highway="trunk", ref="NH 7")
    (road,) = roads(m.save(tmp_path / "all.osm.pbf"), tmp_path / "roads.osm.pbf")
    assert len(road["points"]) == 2


# --- the downloads ---


class Shelf:
    def __init__(self, **files):
        self.files, self.asked = files, []

    def get(self, address, **options):
        self.asked.append(address)
        content = self.files[address.rsplit("/", 1)[-1].split(".")[0]]
        return type("Reply", (), {"content": content, "raise_for_status": lambda self: None})()


def test_every_file_is_downloaded_once(tmp_path):
    shelf = Shelf(airports=b"new")
    address = "https://example.org/airports.csv"
    assert sources.fetch(address, tmp_path / "lists" / "airports.csv", shelf).read_bytes() == b"new"
    assert sources.fetch(address, tmp_path / "lists" / "airports.csv", shelf).read_bytes() == b"new"
    assert shelf.asked == [address]


def test_everything_ends_up_in_one_atlas_that_says_where_it_comes_from(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("LIT_WORK", str(tmp_path))
    m = Map()
    m.way((20, 80), (20, 80.1), highway="trunk", ref="NH 7")
    (tmp_path / "osm").mkdir()
    m.save(tmp_path / "osm" / "india-latest.osm.pbf")
    (tmp_path / "osm" / "sites.json").write_text(json.dumps({"sites": [site()]}))
    lists = tmp_path / "lists"
    book(
        lists / "coal.xlsx", "Units", UNITS, ("India", "Hill power station", "Unit 1", "operating", 2016, 20.0, 80.0, "", "")
    )
    monkeypatch.setattr(sources, "LISTS", {"coal": replace(sources.LISTS["coal"], address="https://example.org/coal.xlsx")})
    table(lists / "airports.csv", AIRPORT)
    table(lists / "Projects.csv", PAPER)
    geonames(tmp_path / "geonames")
    sources.main()
    atlas = Atlas(tmp_path / "atlas.db")
    assert {one["source"] for one in atlas.things(20, 80, km=1)} == {"OpenStreetMap", "Global Energy Monitor", "OurAirports"}
    assert atlas.roads(20, 80, km=1)[0]["ref"] == "NH 7"
    assert atlas.villages(20.8, 78.2, km=1)[0]["name"] == "Virul"
    assert atlas.applications(["Virul"], "Maharashtra", 5)[0]["company"] == "HILL STEEL PRIVATE LIMITED"
    assert set(atlas.credits()) >= {"OpenStreetMap", "Global Energy Monitor", "OurAirports", "GeoNames", "PARIVESH"}
    assert "3 things, 1 roads, 1 villages, 1 applications" in capsys.readouterr().out
