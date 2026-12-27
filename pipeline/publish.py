"""The data of the website: packed for the release site-data, put back from there, and checked before it goes online.

    python -m pipeline.publish pack archives [map names rivers new-lights]
    python -m pipeline.publish unpack archives
    python -m pipeline.publish check web/dist

docs/publishing.md tells how they are used, and pipeline/public.py what may go online.
"""

import argparse
import gzip
import hashlib
import json
import sys
import tarfile
from datetime import date
from pathlib import Path

from pipeline.paths import site
from pipeline.public import PARTS, check_data, check_website, lights_far_from_towns, parts_of

LIST = "site-data.json"  # size and hash of every archive
UNKNOWN = "work/lights.json is not here, and without it nobody can look for the places of lights without a name"


class Refused(Exception):
    """One line for each problem."""


def pack(folder: Path, archives: Path, parts: list[str] | None = None) -> dict[str, dict]:
    """One archive for each part, and the list of all. Parts that are not packed now stay in the list as they are."""
    if not lights_far_from_towns().exists():
        raise Refused(f"{UNKNOWN}, so nothing is packed on this computer")
    if problems := check_data(folder, parts):
        raise Refused("\n".join(problems))
    archives.mkdir(parents=True, exist_ok=True)
    list_of_all = archives / LIST
    listed = json.loads(list_of_all.read_text())["archives"] if list_of_all.exists() else {}
    for part in parts or parts_of(folder):
        names, file = sorted(PARTS[part](folder)), archives / f"data-{part}.tar.gz"
        with (
            file.open("wb") as raw,
            gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as packed,
            tarfile.open(fileobj=packed, mode="w", dereference=True) as tar,
        ):
            for name in names:
                tar.add(folder / name, name, filter=_plain)
        listed[file.name] = {"files": len(names), "bytes": file.stat().st_size, "sha256": _hash(file)}
    list_of_all.write_text(json.dumps({"made": date.today().isoformat(), "archives": listed}, indent=2))
    return listed


def _plain(entry: tarfile.TarInfo) -> tarfile.TarInfo:
    """Without the time and the name of the person at this computer, so that the same files give the same archive."""
    entry.uid = entry.gid = entry.mtime = 0
    entry.uname = entry.gname = ""
    entry.mode = 0o644
    return entry


def _hash(file: Path) -> str:
    with file.open("rb") as content:
        return hashlib.file_digest(content, "sha256").hexdigest()


def unpack(archives: Path, folder: Path) -> dict[str, dict]:
    """Puts the files back, when every archive is the one in the list."""
    if not (archives / LIST).exists():
        raise Refused(f"{LIST} is missing")
    listed = json.loads((archives / LIST).read_text())["archives"]
    others = {file.name for file in archives.glob("data-*.tar.gz")} - listed.keys()
    problems = [f"{name} is not in {LIST}. Load the list of the release before you pack" for name in sorted(others)]
    for name, said in listed.items():
        file = archives / name
        if not file.exists():
            problems.append(f"{name} is missing")
        elif (file.stat().st_size, _hash(file)) != (said["bytes"], said["sha256"]):
            problems.append(
                f"{name} has {file.stat().st_size} bytes and is not the archive in {LIST}, which has {said['bytes']}"
            )
    if problems:
        raise Refused("\n".join(problems))
    for name in listed:
        with tarfile.open(archives / name) as tar:
            tar.extractall(folder, filter="data")
    return listed


def check(folder: Path) -> str:
    """How large it is, when the website or its data may go online."""
    whole = (folder / "index.html").exists()
    if problems := (check_website if whole else check_data)(folder):
        raise Refused("\n".join(problems))
    sizes = [file.stat().st_size for file in folder.rglob("*") if file.is_file()]
    said = f"{'the website' if whole else 'its data'} may go online: {len(sizes)} files, {sum(sizes) / 1e6:.1f} MB"
    return said if lights_far_from_towns().exists() else f"{said}\n({UNKNOWN}. `pack` has done that for the data)"


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m pipeline.publish", description=__doc__.split("\n")[0])
    does = parser.add_subparsers(dest="does", required=True)
    packs = does.add_parser("pack", help="make the archives from the data of the website")
    packs.add_argument("folder", type=Path, help="where the archives go")
    packs.add_argument("parts", nargs="*", choices=[[], *PARTS], default=[], help="only some of them")
    does.add_parser("unpack", help="put the data back").add_argument("folder", type=Path, help="where the archives are")
    does.add_parser("check", help="may this go online?").add_argument("folder", type=Path, help="the website or its data")
    asked = parser.parse_args(arguments)
    try:
        if asked.does == "check":
            print(check(asked.folder))
            return 0
        listed = pack(site(), asked.folder, asked.parts or None) if asked.does == "pack" else unpack(asked.folder, site())
        for name, one in listed.items():
            print(f"{name}: {one['files']} files, {one['bytes'] / 1e6:.1f} MB")
    except Refused as problem:
        lines = str(problem).splitlines()
        print("Refused:", *lines[:20], sep="\n", file=sys.stderr)
        if len(lines) > 20:
            print(f"and {len(lines) - 20} more", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
