import json
import re
import shutil
import tarfile
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from pipeline import public
from pipeline.public import check_data, check_website
from pipeline.publish import LIST, Refused, main, pack, unpack

KIA = 100085  # the only light far from a town that has a name here
UNNAMED = {"id": 100086, "lat": 21.3456, "lon": 80.1234}


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content if isinstance(content, str) else json.dumps(content, ensure_ascii=False))


def picture(path, size):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("L", size, 90).save(path, lossless=True)


def river(data, light, weeks=30):
    about = {"light": light, "first": "2012-01-24", "step": 7, "weeks": weeks, "yearly": False, "seen": "1" * weeks}
    write(data / f"river/{light}.json", about | {"years": {"light": [14.76, 15.5]}})
    picture(data / f"river/{light}.webp", (48, weeks))


def change(path, edit):
    content = json.loads(path.read_text())
    edit(content)
    write(path, content)


@pytest.fixture
def data(tmp_path, monkeypatch):
    """The data of a website with three towns, two of which share a light, and one new light with a name."""
    monkeypatch.setenv("LIT_WORK", str(tmp_path / "work"))
    monkeypatch.setenv("LIT_SITE", str(tmp_path / "data"))
    folder = tmp_path / "data"
    tiles = {"folder": "tiles", "size": 8, "columns": 2, "rows": 2, "empty": ["1-1"]}
    write(folder / "map/map.json", {"pictures": [{"file": "india.webp", "width": 20, "height": 10}], "tiles": tiles})
    picture(folder / "map/india.webp", (20, 20))
    for tile in ("0-0", "0-1", "1-0"):
        picture(folder / f"map/tiles/{tile}.webp", (12, 24))
    lights = [[15.27, 76.39, 22.44, "Hosapete"], None, [13.35, 74.78, 10.84, "Udupi", "Manipal"]]
    lists = {"state": [0, 0, 0], "size": "654", "from": "ooo"}
    places = {"match": "d00e", "states": ["Karnataka"], "lights": lights, **lists}
    write(folder / "places.json", places)
    texts = {"kannada": ["ಹೊಸಪೇಟೆ", "ಉಡುಪಿ", ""], "hindi": ["", "", ""], "other": [["Hospet"], [], []]}
    write(folder / "spellings.json", {"match": "d00e", **texts, "from": {"kannada": "ww-", "hindi": "---"}})
    river(folder, 0)
    river(folder, 2)
    day = {name: {"file": f"daylight/{KIA}-{name}.webp", "date": "2026-02-06"} for name in ("before", "after")}
    light = {"id": KIA, "lat": 14.1614, "lon": 77.6228, "name": "Kia car factory", "day": {"across": 5.0, **day}}
    write(folder / "new-lights.json", {"lights": [light]})
    river(folder, KIA)
    for name in ("before", "after"):
        picture(folder / f"daylight/{KIA}-{name}.webp", (50, 50))
    write(tmp_path / "work/lights.json", {"lights": [UNNAMED, {"id": KIA, "lat": 14.1614, "lon": 77.6228}]})
    assert check_data(folder) == []
    return folder


@pytest.fixture
def website(data, tmp_path):
    """The same data in a website, with names as Vite writes them."""
    folder = tmp_path / "dist"
    shutil.copytree(data, folder / "data")
    write(
        folder / "index.html",
        """<link rel="icon" href="data:," /><link href="data/map/map.json" as="fetch" />
        <script type="module" src="./assets/index-UDn1c7Lk.js"></script><a href="last-night/">Last night</a>
        <source srcset="./assets/still-wide-BFjLZLlb.webp 1x, ./assets/still-tall-QG9nDcUu.webp 2x" />""",
    )
    write(
        folder / "last-night/index.html",
        """<link rel="stylesheet" href="../assets/pages-DkgSHfUx.css">
        <img src="small.jpg"><a href="../?at=1#x">Map</a><a href="https://example.org/?id=100086">Source</a>""",
    )
    write(folder / "assets/pages-DkgSHfUx.css", "@font-face{src:url(./anek-LkFqdTev.woff2)format(woff2)}p{color:#100086}")
    write(folder / "assets/index-UDn1c7Lk.js", "new Worker(new URL(new URL(`strips-TzFZgAY6.js`,import.meta.url).href))")
    write(folder / "assets/strips-TzFZgAY6.js", "const zoom=12.25,west=80.5")
    write(folder / "assets/anek-LkFqdTev.woff2", "wOF2")
    for name in ("still-wide-BFjLZLlb", "still-tall-QG9nDcUu"):
        picture(folder / f"assets/{name}.webp", (30, 20))
    for name in ("phone", "small", "mac"):
        Image.new("RGB", (8, 8)).save(folder / f"last-night/{name}.jpg")
    for name in ("last-night", "mornings"):
        write(folder / f"last-night/{name}.json", {})
    assert check_website(folder) == []
    return folder


def contents(folder):
    return {str(file.relative_to(folder)): file.read_bytes() for file in folder.rglob("*") if file.is_file()}


# --- the archives


def test_what_is_packed_comes_back_as_it_was(data, tmp_path):
    pack(data, tmp_path / "archives")
    unpack(tmp_path / "archives", tmp_path / "copy")
    assert contents(tmp_path / "copy") == contents(data)


def test_the_archives_do_not_tell_who_made_them_and_when(data, tmp_path):
    for name, rights in (("first", 0o600), ("second", 0o755)):
        (data / "places.json").chmod(rights)
        pack(data, tmp_path / name)
    packed = {name: content for name, content in contents(tmp_path / "first").items() if name != LIST}
    assert packed == {name: content for name, content in contents(tmp_path / "second").items() if name != LIST}
    with tarfile.open(tmp_path / "first/data-names.tar.gz") as archive:
        assert {(one.uname, one.gname, one.uid, one.mtime, one.mode) for one in archive} == {("", "", 0, 0, 0o644)}


def test_one_part_can_be_renewed_alone(data, tmp_path):
    pack(data, tmp_path / "archives")
    before = contents(tmp_path / "archives")
    change(data / "new-lights.json", lambda new: new["lights"][0].update(name="Kia"))
    pack(data, tmp_path / "archives", ["new-lights"])
    after = contents(tmp_path / "archives")
    assert {name for name in after if after[name] != before.get(name)} == {LIST, "data-new-lights.tar.gz"}
    unpack(tmp_path / "archives", tmp_path / "copy")
    assert contents(tmp_path / "copy") == contents(data)


def test_without_new_lights_the_rest_is_packed(data, tmp_path):
    for name in ("new-lights.json", "daylight", f"river/{KIA}.json", f"river/{KIA}.webp"):
        shutil.rmtree(data / name) if (data / name).is_dir() else (data / name).unlink()
    pack(data, tmp_path / "archives")
    assert set(json.loads((tmp_path / "archives" / LIST).read_text())["archives"]) == {
        "data-map.tar.gz",
        "data-names.tar.gz",
        "data-rivers.tar.gz",
    }


@pytest.mark.parametrize("harm", ["damaged", "shorter", "missing", "no list"])
def test_a_harmed_archive_is_refused_and_nothing_is_unpacked(data, tmp_path, harm):
    archives = tmp_path / "archives"
    pack(data, archives)
    file = archives / "data-rivers.tar.gz"
    content = bytearray(file.read_bytes())
    content[len(content) // 2] ^= 1
    if harm == "damaged":
        file.write_bytes(content)
    elif harm == "shorter":
        file.write_bytes(content[:-100])
    else:
        (file if harm == "missing" else archives / LIST).unlink()
    with pytest.raises(Refused, match=LIST if harm == "no list" else "data-rivers"):
        unpack(archives, tmp_path / "copy")
    assert not (tmp_path / "copy").exists()


def test_an_archive_that_the_list_does_not_name_is_refused(data, tmp_path):
    """Somebody packed without the list of the release. The new lights would leave the website, and nobody would see it."""
    archives = tmp_path / "archives"
    pack(data, archives)
    (archives / LIST).unlink()
    pack(data, archives, ["map", "names", "rivers"])
    with pytest.raises(Refused, match="data-new-lights"):
        unpack(archives, tmp_path / "copy")
    assert not (tmp_path / "copy").exists()


def test_a_file_that_is_only_a_link_here_is_packed_as_a_file(data, tmp_path):
    shutil.move(data / "map/india.webp", tmp_path / "elsewhere.webp")
    (data / "map/india.webp").symlink_to(tmp_path / "elsewhere.webp")
    pack(data, tmp_path / "archives")
    unpack(tmp_path / "archives", tmp_path / "copy")
    assert contents(tmp_path / "copy") == contents(data)


# --- what must not go online


@pytest.mark.parametrize(
    "name",
    [
        "lights.json",
        "towns.json",
        "known.json",
        "changes.json",
        "notes.txt",
        "map/late.png",
        "map/tiles/1-1.webp",
        "river/1.json",
        f"river/{UNNAMED['id']}.json",
        "river/900003.webp",
        f"daylight/{UNNAMED['id']}-after.webp",
        "wallpaper/lights.json",
    ],
)
def test_a_file_that_nobody_may_ask_for_is_refused(data, tmp_path, name):
    write(data / name, "{}")
    assert any(problem.startswith(name) for problem in check_data(data))
    with pytest.raises(Refused, match=re.escape(name)):
        pack(data, tmp_path / "archives")
    assert not (tmp_path / "archives").exists()


def test_the_photographs_have_a_way_of_their_own(data, tmp_path):
    write(data / "wallpaper/phone.jpg", "")
    pack(data, tmp_path / "archives")
    unpack(tmp_path / "archives", tmp_path / "copy")
    assert not (tmp_path / "copy/wallpaper").exists()


def test_a_light_without_a_name_is_refused(data):
    change(data / "places.json", lambda places: places["lights"][2].__delitem__(slice(3, None)))
    assert any("light 2 has no name" in problem for problem in check_data(data))
    change(data / "new-lights.json", lambda new: new["lights"][0].update(name=""))
    assert any(f"light {KIA} has no name" in problem for problem in check_data(data))


@pytest.mark.parametrize("number", [99_999, 900_000])
def test_a_new_light_needs_a_number_of_those_far_from_towns(data, number):
    for file in (data / "river").glob(f"{KIA}.*"):
        file.unlink()
    river(data, number)
    change(data / "new-lights.json", lambda new: new["lights"][0].update(id=number))
    assert any(f"new-lights.json: {number}" in problem for problem in check_data(data))


@pytest.mark.parametrize("shown", [[[100086]], {"100086": 5}, "100086", "river/100086.json", "?place=100086"])
def test_the_number_of_an_unnamed_light_is_found_in_every_list(data, shown):
    change(data / "river/2.json", lambda one: one.update(neighbours=shown))
    assert any("river/2.json" in problem and "100086" in problem for problem in check_data(data))


def test_the_first_number_of_those_far_from_towns_is_found_even_when_nobody_knows_the_light(data):
    change(data / "river/2.json", lambda one: one.update(neighbour=100_000))
    assert any("100000" in problem for problem in check_data(data))


@pytest.mark.parametrize(
    "shown",
    [
        KIA,
        f"river/{KIA}.json",
        99_999,
        "#100086",
        "0.100086",
        "1000861",
        "The works can make 100086 tonnes of steel a year",
        "https://pib.gov.in/newsite/PrintRelease.aspx?relid=100086",  # such numbers are from 2013 and 2014
        "https://example.org/news/sk-group-will-build-a-battery-works-in-karnataka",
        [21.3456, 78.1234],
        "21.3456",
    ],
)
def test_other_numbers_are_no_reason_to_stop(data, shown):
    change(data / "river/2.json", lambda one: one.update(note=shown))
    assert check_data(data) == []


@pytest.mark.parametrize(
    "shown",
    [
        {"lat": 21.35, "lon": 80.12},
        {"latitude": 21.35, "longitude": 80.12},
        [21.35, 80.12, 5.2],
        [80.12, 21.35],
        "at 21.3456, 80.1234",
        "https://www.openstreetmap.org/#map=15/21.3456/80.1234",
    ],
)
def test_the_place_of_an_unnamed_light_is_found(data, shown):
    change(data / "new-lights.json", lambda new: new["lights"][0].update(near=[shown]))
    problems = check_data(data)
    assert len(problems) == 1
    assert "new-lights.json" in problems[0]
    assert not re.search(r"21\.3|80\.1", problems[0])  # everybody can read the log of a public repository


def test_nothing_is_packed_where_nobody_knows_the_unnamed_lights(data, tmp_path):
    (tmp_path / "work/lights.json").unlink()
    with pytest.raises(Refused, match=r"lights\.json"):
        pack(data, tmp_path / "archives")
    assert not (tmp_path / "archives").exists()


# --- is it complete


@pytest.mark.parametrize(
    "name", ["map/india.webp", "map/tiles/0-1.webp", "spellings.json", "river/0.webp", "river/2.json", f"river/{KIA}.webp"]
)
@pytest.mark.parametrize("harm", ["missing", "broken"])
def test_a_missing_or_broken_file_is_found(data, name, harm):
    (data / name).unlink() if harm == "missing" else (data / name).write_bytes(b"RIFF")
    assert any(name in problem for problem in check_data(data))


def test_a_picture_with_another_size_is_found(data):
    picture(data / "river/0.webp", (48, 29))
    picture(data / "map/tiles/1-0.webp", (12, 12))
    problems = check_data(data)
    assert len(problems) == 2
    assert "river/0.webp" in problems[1]


def test_places_and_spellings_have_to_belong_together(data):
    change(data / "spellings.json", lambda spellings: spellings.update(match="beef"))
    assert any("match" in problem for problem in check_data(data))


@pytest.mark.parametrize("field", ["state", "size", "from", "kannada", "hindi", "other", "from.kannada", "from.hindi"])
def test_every_list_has_one_entry_for_every_place(data, field):
    def shorten(content):
        *outer, name = field.split(".")
        inside = content[outer[0]] if outer else content
        inside[name] = inside[name][:-1]

    change(data / ("places.json" if field in ("state", "size", "from") else "spellings.json"), shorten)
    assert any(f"{field} has 2 entries for 3 places" in problem for problem in check_data(data))


def test_a_river_says_for_every_week_whether_it_was_seen(data):
    change(data / "river/0.json", lambda one: one.update(seen=one["seen"][:-1]))
    assert any("river/0.json" in problem and "29" in problem for problem in check_data(data))


def near_a_border(data, rows, seen):
    """Makes light 2 a town near a border, with one row and one letter for every week from January 2012 on."""
    river(data, 2, weeks=len(rows))
    change(data / "river/2.json", lambda one: one.update(yearly=True, seen=seen))
    grey = np.repeat(np.array(rows, np.uint8)[:, None], 48, axis=1)
    Image.fromarray(grey).save(data / "river/2.webp", quality=60)


def test_near_a_border_a_river_with_one_value_a_year_may_go_online(data):
    near_a_border(data, [40] * 49 + [160] * 53 + [60] * 20, "1" * 49 + "0" * 53 + "1" * 20)  # 2013 has 53 Tuesdays
    assert check_data(data) == []


def test_near_a_border_nobody_can_see_when_the_lights_went_out_for_a_week(data):
    near_a_border(data, [40] * 49 + [160] * 20 + [20] + [160] * 31, "1" * 101)
    assert any("river/2" in problem and "year" in problem for problem in check_data(data))


def test_near_a_border_nobody_can_see_which_weeks_were_clear(data):
    near_a_border(data, [40] * 49 + [160] * 52, "1" * 60 + "0" + "1" * 40)
    assert any("river/2" in problem and "year" in problem for problem in check_data(data))


def test_a_river_from_before_its_town_was_known_to_be_near_a_border_is_found(data, tmp_path):
    towns = [{"id": 0, "yearly": False}, {"id": 2, "yearly": True}]
    write(tmp_path / "work/towns.json", {"lights": towns})
    problems = check_data(data)
    assert len(problems) == 1
    assert "river/2" in problems[0]
    assert "border" in problems[0]


def test_new_lights_have_the_form_that_is_in_the_documents(data):
    text = (Path(__file__).parents[1] / "docs" / "data.md").read_text()
    example = json.loads(re.search(r"### `new-lights\.json`.*?```json\n(.*?)```", text, re.S)[1])
    for file in [*(data / "daylight").iterdir(), *(data / "river").glob(f"{KIA}.*")]:
        file.unlink()
    write(data / "new-lights.json", example)
    for light in example["lights"]:
        river(data, light["id"])
        for name in light["day"].keys() & {"before", "after"}:
            picture(data / light["day"][name]["file"], (50, 50))
    assert check_data(data) == []


def test_the_river_of_another_light_is_found(data):
    shutil.copy(data / "river/0.json", data / "river/2.json")
    assert any("river/2.json" in problem for problem in check_data(data))


def test_numbers_that_nobody_keeps_do_not_go_online(data):
    change(data / "places.json", lambda places: places.update(provisional=True))
    assert any("provisional" in problem for problem in check_data(data))


# --- the website


@pytest.mark.parametrize(
    "name",
    [
        "last-night/index.html",
        "last-night/phone.jpg",
        "last-night/small.jpg",
        "last-night/mac.jpg",
        "last-night/last-night.json",
        "last-night/mornings.json",
        "assets/index-UDn1c7Lk.js",
        "assets/strips-TzFZgAY6.js",
        "assets/pages-DkgSHfUx.css",
        "assets/anek-LkFqdTev.woff2",
        "assets/still-wide-BFjLZLlb.webp",
        "assets/still-tall-QG9nDcUu.webp",
    ],
)
@pytest.mark.parametrize("harm", ["missing", "empty"])
def test_a_page_that_asks_for_a_missing_or_empty_file_is_found(website, name, harm):
    (website / name).unlink() if harm == "missing" else (website / name).write_bytes(b"")
    assert any(name in problem for problem in check_website(website))


def test_a_broken_picture_of_a_page_is_found(website):
    (website / "assets/still-wide-BFjLZLlb.webp").write_bytes(b"RIFF")
    assert any("still-wide" in problem for problem in check_website(website))


@pytest.mark.parametrize("name", ["lights.csv", "assets/index-UDn1c7Lk.js.map", "notes", ".hidden", "data/wallpaper/x.json"])
def test_a_kind_of_file_that_the_check_does_not_know_stays_offline(website, name):
    write(website / name, json.dumps(UNNAMED))
    problems = check_website(website)
    assert len(problems) == 1
    assert problems[0].startswith(name.removeprefix("data/"))


@pytest.mark.parametrize("name", ["robots.txt", "sitemap.xml", "app.webmanifest", "card.png", "assets/map-UDn1c7Lk.svg"])
def test_the_usual_files_of_a_website_may_go_online(website, name):
    picture(website / name, (8, 8)) if name.endswith("png") else write(website / name, "{}")
    assert check_website(website) == []


def test_a_website_that_is_too_large_for_github_pages_is_refused(website, monkeypatch):
    assert public.LARGEST < 1_000_000_000
    monkeypatch.setattr(public, "LARGEST", 1_000)
    assert any("MB" in problem for problem in check_website(website))


@pytest.mark.parametrize(
    "text",
    [
        "fetch('https://raw.githubusercontent.com/x/y/last-night/phone.jpg')",  # some networks in India have blocked it
        "const start = { lon: 80.123, lat: 21.346 }",
        "const start = [21.346, 80.123]",
        "location.search = '?place=100086'",
        "const light = { id: 100086 }",
    ],
)
def test_the_code_of_the_website_is_read_too(website, text):
    write(website / "assets/strips-TzFZgAY6.js", text)
    problems = check_website(website)
    assert len(problems) == 1
    assert "assets/strips-TzFZgAY6.js" in problems[0]


@pytest.mark.parametrize("start", ["ghp_", "ghs_", "github_pat_", "AKIA", "AIza", "sk-", "gsk_"])
@pytest.mark.parametrize("name", ["assets/strips-TzFZgAY6.js", "data/river/2.json"])
def test_a_key_is_found_everywhere(website, name, start):
    key, file = start + 40 * "a", website / name
    write(file, f"const key = '{key}'") if name.endswith(".js") else change(file, lambda one: one.update(key=key))
    problems = check_website(website)
    assert len(problems) == 1
    assert "looks like a key" in problems[0]
    assert key not in problems[0]


# --- the command


def test_the_command_says_what_is_wrong_and_ends_with_one(data, website, tmp_path, capsys):
    archives = str(tmp_path / "archives")
    assert main(["pack", archives]) == 0
    shutil.rmtree(data)
    assert main(["unpack", archives]) == 0
    assert main(["check", str(data)]) == main(["check", str(website)]) == 0
    said = capsys.readouterr().out
    assert "MB" in said
    assert "lights.json" not in said
    (tmp_path / "work/lights.json").unlink()
    assert main(["check", str(website)]) == 0
    assert "lights.json is not here" in capsys.readouterr().out  # then it could not look for all of them
    (website / "data/river/2.webp").unlink()
    assert main(["check", str(website)]) == 1
    assert "river/2.webp" in capsys.readouterr().err


def test_the_list_of_public_files_is_the_one_in_the_documents(data):
    text = (Path(__file__).parents[1] / "docs" / "data.md").read_text()
    table = text[text.index("## In `web/public/data/`") : text.index("### `towns.json`")]
    listed = re.findall(r"`([^`]+)`", "\n".join(row.split("|")[1] for row in table.splitlines() if row.startswith("| `")))
    patterns = [re.escape(name).replace(r"\*", ".+").replace("<light>", r"\d+") for name in listed]
    assert len(patterns) > 8
    for name in contents(data):
        assert any(re.fullmatch(pattern, name) for pattern in patterns), name
