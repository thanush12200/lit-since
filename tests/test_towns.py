"""The places in these tests are invented."""

import json
import zipfile

import numpy as np
import pytest
from PIL import Image

from pipeline import towns
from pipeline.join import join, numbered
from pipeline.pictures import INDIA, to_grey
from pipeline.towns import believable, for_site, named


def geo(number, name, lat, lon=80.0, people=20000, other=(), quarter=False):
    """A place as pipeline.geonames gives it."""
    return {
        "id": number,
        "name": name,
        "other": list(other),
        "lat": lat,
        "lon": lon,
        "people": people,
        "quarter": quarter,
    }


def mapped(number, name, lat, lon=80.0, kind="town", state="Karnataka", **more):
    """A place as pipeline.osm gives it."""
    return {"osm": f"n{number}", "kind": kind, "name": name, "lat": lat, "lon": lon, "state": state} | more


def record(geonames, town, items):
    [place] = join(geonames, [town], items)
    return named(place, numbered(items))


def item(english, lat=20.0, lon=80.0, geonames=("1",), **more):
    return {"geonames": list(geonames), "other": [], "english": english, "lat": lat, "lon": lon} | more


def test_a_colonial_name_gives_way_to_the_name_of_today_and_can_still_be_found():
    found = record(
        [geo(1, "Closepeth", 20.0, other=["Ramanagaram"])],
        mapped(7, "Ramanagaram", 20.0, other=["Shamsabad"]),
        {"Q1": item("Ramanagara", other=["Closepet"])},
    )
    assert found["name"] == "Ramanagaram"
    assert set(found["other"]) == {"Closepeth", "Shamsabad", "Ramanagara", "Closepet"}
    assert found["from"][0] == "o"


def test_two_sources_overrule_a_typing_error_in_the_third():
    town = mapped(7, "Hosanagr", 20.0)
    assert record([geo(1, "Hosanagar", 20.0)], town, {"Q1": item("Hosanagar")})["name"] == "Hosanagar"


def test_both_names_on_the_map_have_a_vote():
    town = mapped(7, "Naragunda", 20.0, english="Nargund")
    found = record([geo(1, "Nargund", 20.0)], town, {})
    assert (found["name"], found["other"], found["from"][0]) == ("Nargund", ["Naragunda"], "o")
    town = mapped(7, "Hubballi", 20.0, english="Hubli")
    assert record([geo(1, "Hubballi", 20.0)], town, {})["name"] == "Hubballi"


def test_the_map_has_two_votes_when_it_repeats_the_name_as_its_english_name():
    items = {"Q1": item("Tumkur")}
    assert record([geo(1, "Tumkur", 20.0)], mapped(7, "Tumakuru", 20.0), items)["name"] == "Tumkur"
    assert record([geo(1, "Tumkur", 20.0)], mapped(7, "Tumakuru", 20.0, english="Tumakuru"), items)["name"] == "Tumakuru"


def test_a_name_that_the_map_calls_old_is_only_another_spelling():
    town = mapped(7, "Doctor Nagar", 20.0, old=["Mhowpur"], other=["Mhowpur"])
    found = record([geo(1, "Mhowpur", 20.0)], town, {"Q1": item("Mhowpur")})
    assert (found["name"], found["other"]) == ("Doctor Nagar", ["Mhowpur"])
    same = mapped(7, "Mysore", 20.0, old=["Mysore"])  # some maps repeat the name of today
    assert record([geo(1, "Mysore", 20.0)], same, {})["name"] == "Mysore"


def test_a_strange_name_on_the_map_does_not_replace_a_known_one():
    town = mapped(7, "Coururent", 20.0, other=["Ranpur"])
    assert record([geo(1, "Ranpur", 20.0)], town, {})["name"] == "Ranpur"
    renamed = {"Q1": item("Coururent")}  # unless Wikidata says so too
    assert record([geo(1, "Ranpur", 20.0)], town, renamed)["name"] == "Coururent"


def test_a_name_has_normal_capitals_and_no_administrative_words():
    assert record([], mapped(7, "kOTDA SANGANI", 20.0), {})["name"] == "Kotda Sangani"
    town = mapped(7, "Rayadurga", 20.0, wikidata="Q1")
    found = record([geo(1, "Rayadrug", 20.0)], town, {"Q1": item("Rayadurg mandal")})
    assert found["name"] == "Rayadurga"
    assert found["other"] == ["Rayadrug"]


def test_an_english_name_that_is_only_a_remark_is_none():
    assert record([], mapped(7, "Kapu", 20.0, english="(Kaup)"), {})["name"] == "Kapu"


def test_a_town_is_not_found_by_the_name_of_its_barracks_or_its_prison():
    town = mapped(7, "Ranpur", 20.0, other=["Ranpur Cantonment"])
    items = {"Q1": item("Ranpur", other=["Ranpur Central Jail"])}
    found = record([geo(1, "Ranpur", 20.0, other=["Ordnance Factory Ranpur", "Rampore"])], town, items)
    assert found["other"] == ["Rampore"]


def test_the_name_is_shown_without_accents_and_not_repeated_as_a_spelling():
    found = record([geo(1, "Badami", 20.0, other=["Badami", "BADAMI", "Vatapi"])], mapped(7, "Bādāmi", 20.0), {})
    assert (found["name"], found["other"]) == ("Badami", ["Vatapi"])


def test_kannada_and_hindi_names_say_where_they_come_from():
    town = mapped(7, "Hosapete", 20.0, kannada="ಹೊಸಪೇಟ", hindi="होसपेट")
    found = record([geo(1, "Hospet", 20.0)], town, {"Q1": item("Hosapete", kannada="ಹೊಸಪೇಟೆ")})
    assert (found["kannada"], found["hindi"]) == ("ಹೊಸಪೇಟೆ", "होसपेट")
    assert found["from"] == "owoo"  # name, Kannada, Hindi, position
    assert found["kind"] == "town"


def test_a_town_that_only_wikidata_has_says_so():
    town = {"wikidata": "Q5", "name": "Newpur", "census": True, "lat": 20.1, "lon": 80.0}
    items = {"Q5": item("Newpur", lat=20.1, geonames=(), hindi="नयापुर")}
    places = join([], [mapped(7, "Maptown", 20.0)], items, [town])
    found = named(min(places, key=lambda place: place.id), numbered(items))
    assert (found["name"], found["hindi"], found["from"], found["lat"]) == ("Newpur", "नयापुर", "w-ww", 20.1)


def test_a_name_in_the_wrong_script_or_of_something_else_is_dropped():
    town = mapped(7, "Hosapete", 20.0, kannada="Hosapete", hindi="होसपेट (शहर)")
    wrong = {"Q1": item("Hosapete", kannada="ರಾಯಚೂರು", hindi="Hospet")}
    found = record([geo(1, "Hosapete", 20.0)], town, wrong)
    assert (found["kannada"], found["hindi"], found["from"][1:3]) == ("", "", "--")


def test_the_name_of_the_temple_does_not_replace_that_of_the_town():
    town = mapped(7, "Ambaji", 20.0, hindi="अम्बाजी")
    found = record([geo(1, "Ambaji", 20.0)], town, {"Q1": item("Ambaji", hindi="अम्बाजी मंदिर")})
    assert (found["hindi"], found["from"][2]) == ("अम्बाजी", "o")


def test_an_item_of_wikidata_that_lies_elsewhere_is_not_used():
    town = mapped(7, "Kamalapuram", 20.0, wikidata="Q9")
    far = {"Q9": item("Kamalapuram", lat=21.0, geonames=(), kannada="ಕಮಲಾಪುರಂ")}
    assert record([geo(1, "Kamalapuram", 20.0)], town, far)["kannada"] == ""


# --- files ---


def place(number, name, light, state="Karnataka", source="owoo", **more):
    empty = {"kannada": "", "hindi": "", "other": [], "people": 9000, "lat": 20.0, "lon": 80.0}
    return {"id": number, "name": name, "state": state, "light": light, "from": source} | empty | more


def light(number, *places, lat=15.2688, bright=24.45):
    return {"id": number, "lat": lat, "lon": 76.3879, "light": bright, "places": list(places)}


def test_a_light_stands_at_the_position_of_its_number_with_the_names_of_its_places():
    places = [
        place(3, "Farpur", 2, state="Goa", source="g-og", hindi="फरपुर"),
        place(2, "Smallpur", 0, state="Andhra Pradesh", source="wo-o", kannada="ಸ್ಮಾಲ್ಪುರ"),
        place(1, "Bigpur", 0, source="ow-o", kannada="ಬಿಗ್ಪುರ", other=["Bigpore", "Bigapur"]),
    ]
    first, second = for_site(places, [light(0, 1, 2), light(2, 3, lat=16.0, bright=1.2)])
    assert first["lights"] == [
        [15.269, 76.388, 24.45, "Bigpur", "Smallpur"],  # a cell is 0.0044 degrees, so this is its eighth part off at most
        None,  # a light that is gone
        [16.0, 76.388, 1.2, "Farpur"],
    ]
    assert [first["states"][n] for n in first["state"]] == ["Karnataka", "Andhra Pradesh", "Goa"]
    assert first["from"] == "owg"
    assert second["kannada"] == ["ಬಿಗ್ಪುರ", "ಸ್ಮಾಲ್ಪುರ", ""]
    assert second["hindi"] == ["", "", "फरपुर"]
    assert second["other"] == [["Bigpore", "Bigapur"], [], []]
    assert second["from"] == {"kannada": "wo-", "hindi": "--o"}


def test_every_place_has_one_digit_for_its_people():
    limits = [5_000, 10_000, 20_000, 50_000, 100_000, 200_000, 500_000, 1_000_000, 3_000_000]
    people = [0, *(many for limit in limits for many in (limit - 1, limit)), 12_442_373]
    places = [place(n, f"Town {n}", n, people=many) for n, many in enumerate(people)]
    first, _ = for_site(places, [light(n, n) for n in reversed(range(len(people)))])
    assert first["size"] == "00112233445566778899"


def test_two_files_that_do_not_belong_together_can_be_noticed():
    places = [place(1, "Bigpur", 0), place(2, "Smallpur", 1)]
    first, second = for_site(places, [light(0, 1), light(1, 2)])
    assert first["match"] == second["match"]
    assert for_site(places, [light(0, 2), light(1, 1)])[0]["match"] != first["match"]


def test_a_hundred_thousand_people_are_never_in_the_dark():
    grey = np.zeros((INDIA.height, INDIA.width), np.uint8)
    x, y = INDIA.cell(20.0, 80.0)
    grey[y - 5 : y + 6, x - 5 : x + 6] = to_grey(12)
    places = [
        place(1, "Citypur", 0, people=300_000),
        place(2, "Subdistrict", 0, people=300_000, lat=21.0),  # the people of the whole area
        place(3, "Nowhere", 0, people=300_000, lat=22.0, source="g--g"),  # only GeoNames has it: a wrong position
        place(4, "Darkpur", 0, people=50_000, lat=23.0, source="g--g"),
        place(5, "Absurd", 0, people=30_000_000),  # a city of a million is brighter still
    ]
    assert {one["name"]: one["people"] for one in believable(places, grey)} == {
        "Citypur": 300_000,
        "Subdistrict": 0,
        "Darkpur": 50_000,
        "Absurd": 0,
    }


@pytest.fixture
def folders(tmp_path, monkeypatch):
    """Downloads and pictures as the other programs leave them, for two towns."""
    work, site = tmp_path / "work", tmp_path / "site"
    monkeypatch.setenv("LIT_WORK", str(work))
    monkeypatch.setenv("LIT_SITE", str(site))
    for name in ("geonames", "osm", "wikidata", "eras"):
        (work / name).mkdir(parents=True)

    def zipped(name, *rows):
        with zipfile.ZipFile(work / "geonames" / name, "w") as archive:
            archive.writestr("IN.txt", "".join("\t".join(map(str, row)) + "\n" for row in rows))

    zipped("IN.zip", [1, "Hospur", "Hospur", "", 20.0, 80.0, "P", "PPL", "IN", *[""] * 5, 90000, "", "", "", ""])
    zipped("alternatenames-IN.zip", [1, 1, "en", "Hospore", *[""] * 6])
    on_map = [mapped(7, "Hosapura", 20.0), mapped(8, "Darkpura", 21.0, people=6000)]
    (work / "osm" / "places.json").write_text(json.dumps({"places": on_map}))
    items = {"Q1": item("Hosapura", kannada="ಹೊಸಪುರ")}
    (work / "wikidata" / "names.json").write_text(json.dumps({"asked": ["1"], "items": items}))
    (work / "wikidata" / "towns.json").write_text("[]")
    nights = {"late": ["2024-01-02", "2024-02-06", "2026-04-21"], "steady": {"factor": 1.1}}
    (work / "eras" / "eras.json").write_text(json.dumps(nights))
    grey = np.zeros((INDIA.height, INDIA.width), np.uint8)
    for lat, lon in ((20.0, 80.0), (21.0, 80.02)):
        x, y = INDIA.cell(lat, lon)
        grey[y - 5 : y + 6, x - 5 : x + 6] = to_grey(20)
    Image.fromarray(grey).save(work / "eras" / "late.png")
    Image.fromarray(np.where(grey, to_grey(10), 0).astype(np.uint8)).save(work / "eras" / "early.png")
    west, south, east, north = box = (80.01, 20.99, 80.03, 21.01)  # beside Darkpura, under the second light
    ring = [[west, south], [east, south], [east, north], [west, north], [west, south]]
    barracks = {"why": "military land", "km": 2, "box": box, "lines": [ring], "site": True}
    (work / "osm" / "closed.json").write_text(json.dumps({"areas": [barracks]}))
    return work, site


def test_the_program_writes_all_places_and_the_files_of_the_site(folders, capsys):
    work, site = folders
    towns.main()
    made = json.loads((work / "towns.json").read_text())
    assert made["late"] == {"first": "2024-01-02", "last": "2026-04-21", "nights": 3}
    assert "OpenStreetMap" in made["credit"] and "ODbL" in made["licence"]  # it leaves this computer too
    assert [(one["name"], one["kannada"], one["from"]) for one in made["places"]] == [
        ("Hosapura", "ಹೊಸಪುರ", "ow-o"),
        ("Darkpura", "", "o--o"),
    ]
    dark, bright = made["lights"]
    assert (dark["name"], bright["name"]) == ("Darkpura", "Hosapura")
    assert dark["light"] < 15 < bright["light"]  # the best box near Darkpura is on closed land
    first, second = (json.loads((site / name).read_text()) for name in ("places.json", "spellings.json"))
    assert first["lights"][1][3:] == ["Hosapura"]
    assert second["other"] == [[], ["Hospur", "Hospore"]]
    assert "OpenStreetMap" in first["credit"] and "ODbL" in second["licence"]
    assert "2 places" in capsys.readouterr().out


def test_a_light_knows_how_bright_it_was_on_the_scale_of_today(folders):
    work, _ = folders
    towns.main()
    _, bright = json.loads((work / "towns.json").read_text())["lights"]
    assert (bright["light"], bright["before"]) == (pytest.approx(20, rel=0.02), pytest.approx(11, rel=0.02))


def test_a_town_near_a_border_gets_only_yearly_values_and_barracks_do_not_matter(folders):
    work, _ = folders
    towns.main()
    assert [one["yearly"] for one in json.loads((work / "towns.json").read_text())["lights"]] == [False, False]
    file = work / "osm" / "closed.json"
    ring = [[79.0, 19.5], [81.0, 19.5], [81.0, 20.5], [79.0, 20.5], [79.0, 19.5]]
    strip = {"why": "within 100 km of the border with Nowhere", "km": 0, "box": [79.0, 19.5, 81.0, 20.5], "lines": [ring]}
    file.write_text(json.dumps({"areas": [*json.loads(file.read_text())["areas"], strip]}))
    towns.main()
    lights = json.loads((work / "towns.json").read_text())["lights"]
    assert {one["name"]: one["yearly"] for one in lights} == {"Darkpura": False, "Hosapura": True}


def test_numbers_of_a_file_that_was_only_a_stand_in_are_not_kept(folders):
    work, _ = folders
    x, y = INDIA.cell(20.0, 80.0)
    last = {"lights": [{"id": 77, "x": x, "y": y}], "next_light": 78}
    (work / "towns.json").write_text(json.dumps(last))
    towns.main()
    assert {one["id"] for one in json.loads((work / "towns.json").read_text())["lights"]} == {77, 78}
    (work / "towns.json").write_text(json.dumps(last | {"provisional": True}))
    towns.main()
    assert {one["id"] for one in json.loads((work / "towns.json").read_text())["lights"]} == {0, 1}


def test_a_stand_in_picture_makes_a_stand_in_file(folders):
    work, site = folders
    towns.main()
    assert "provisional" not in json.loads((work / "towns.json").read_text())
    stand_in = {"late": ["2024-01-02"], "steady": {"factor": 1.0}, "provisional": True}
    (work / "eras" / "eras.json").write_text(json.dumps(stand_in))
    towns.main()
    assert json.loads((work / "towns.json").read_text())["provisional"] is True
    assert json.loads((site / "places.json").read_text())["provisional"] is True
