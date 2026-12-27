"""Articles of Wikipedia about a place, and single sentences from them.

Wikipedia allows ten questions a minute to programs that name nobody to write to. So there is a pause
between two questions, and every answer is kept: the same question is asked only once.

An article about barracks, a prison or a nuclear site does not exist for us, and no other one says a word about them.
"""

import json
import re
import time
from hashlib import sha256
from pathlib import Path
from threading import Lock
from urllib.parse import quote

import requests

from pipeline.near import distance
from pipeline.osm import sensitive_name
from pipeline.proof import APART

from .tools import Record, only_neighbour, record

ADDRESS = "https://en.wikipedia.org/w/api.php"
AGENT = {"User-Agent": "lit-since/0.1 (night lights of India; python-requests)"}
PAUSE = 6.5  # seconds between two questions
PATIENCE = 60  # seconds. Whoever is sent away for longer goes on without an answer
BUSY = "Wikipedia does not answer now"
AT_ONCE = 20  # beginnings of articles that Wikipedia gives in one answer
SHORT = {"exintro": 1, "exsentences": 2, "exlimit": AT_ONCE}
SENTENCES = 6
# No sentence ends behind these
SHORTENED = re.compile(r"\b([A-Z]|Dr|Mr|Mrs|Ms|St|Shri|Smt|No|Rs|Ltd|Pvt|Co|Inc|approx|vs|km|sq|Jr|Sr)\.$")


class Wikipedia:
    def __init__(self, folder: Path, session=requests, clock=time.monotonic, sleep=time.sleep):
        self.folder, self.session, self.clock, self.sleep = folder, session, clock, sleep
        self.next, self.lock = 0.0, Lock()

    def near(self, lat: float, lon: float, most: int = 8) -> list[Record]:
        """Articles about something so near that it can be the answer, the nearest first."""
        around = {"generator": "geosearch", "ggscoord": f"{lat:.4f}|{lon:.4f}", "ggsradius": 1000 * APART}
        found = [_article(page, lat, lon) for page in self._pages(around | {"ggslimit": AT_ONCE} | SHORT)]
        found = [one for one in found if not only_neighbour(one)]
        return sorted(found, key=lambda one: (one["km"] is None, one["km"]))[:most]

    def search(self, lat: float, lon: float, words: str, most: int = 5) -> list[Record]:
        """Articles with these words, the best fit first."""
        pages = self._pages({"generator": "search", "gsrsearch": words, "gsrlimit": most} | SHORT)
        return [_article(page, lat, lon) for page in sorted(pages, key=lambda page: page["index"])]

    def read(self, lat: float, lon: float, title: str, words: str) -> list[Record]:
        """An article with the sentences that have most of these words."""
        if not (pages := self._pages({"titles": title})):
            raise LookupError(f'Wikipedia has no article "{title}". Search for it first.')
        if not (said := _sentences_with(words, pages[0].get("extract", ""))):
            raise LookupError(f'The article "{title}" has no sentence with these words.')
        return [_article(pages[0], lat, lon, " ... ".join(said))]

    def _pages(self, asked: dict) -> list[dict]:
        fixed = {"action": "query", "format": "json", "formatversion": 2, "prop": "extracts|coordinates", "explaintext": 1}
        question = fixed | {"redirects": 1, "colimit": AT_ONCE} | asked
        kept = self.folder / f"{sha256(json.dumps(question, sort_keys=True).encode()).hexdigest()[:24]}.json"
        with self.lock:  # tools can run side by side, but only one of them asks
            if not kept.exists():
                pages = self._ask(question).get("query", {}).get("pages", [])
                self.folder.mkdir(parents=True, exist_ok=True)
                part = kept.with_suffix(".part")
                part.write_text(json.dumps(pages, ensure_ascii=False))
                part.replace(kept)
        return [page for page in json.loads(kept.read_text()) if "missing" not in page and not _secret(page)]

    def _ask(self, question: dict) -> dict:
        """One question, and a second try after a refusal. Whoever is told to come back later does not come earlier."""
        for _ in range(2):
            if (wait := self.next - self.clock()) > PATIENCE:
                break
            if wait > 0:
                self.sleep(wait)
            reply = self.session.get(ADDRESS, params=question, headers=AGENT, timeout=30)
            self.next = self.clock() + PAUSE
            answer = reply.json() if reply.status_code == 200 else {"error": reply.status_code}
            if "error" not in answer:
                return answer
            later = reply.headers.get("Retry-After", "")
            self.next = self.clock() + max(PAUSE, int(later) if later.isdigit() else 0)
        raise LookupError(BUSY)


def _secret(page: dict) -> bool:
    """Is the article about something that must not be named? Its first sentence says what it is about."""
    return _closed(page["title"]) or any(map(_closed, _split(page.get("extract", ""))[:1]))


def _closed(text: str) -> bool:
    return bool(sensitive_name({"name": text}))


def _article(page: dict, lat: float, lon: float, said: str | None = None) -> Record:
    """An article with these sentences of it, or with all that Wikipedia sent."""
    spot = (page.get("coordinates") or [None])[0]
    facts = {
        "kind": "article",
        "name": page["title"],
        "link": f"https://en.wikipedia.org/wiki/{quote(page['title'].replace(' ', '_'))}",
    }
    if spot:
        facts |= {"km": round(distance({"lat": lat, "lon": lon}, spot), 1), "spot": [spot["lat"], spot["lon"]]}
    text = " ".join(_sentences(page.get("extract", ""))) if said is None else said
    return record(facts, "Wikipedia", f'article "{page["title"]}"', quote=text)


def _sentences_with(words: str, text: str) -> list[str]:
    wanted = _words(words)
    told = [(len(wanted & _words(one)), one) for one in _sentences(text)]
    best = sorted((count for count, _ in told if count), reverse=True)[:SENTENCES]
    return [one for count, one in told if best and count >= best[-1]][:SENTENCES]


def _words(text: str) -> set[str]:
    return set(re.findall(r"\w+", text.casefold()))


def _sentences(text: str) -> list[str]:
    return [one for one in _split(text) if not _closed(one)]


def _split(text: str) -> list[str]:
    found = []
    for line in text.splitlines():
        if line.startswith("="):
            continue  # a heading
        for piece in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])", line.strip()):
            if found and SHORTENED.search(found[-1]):
                found[-1] += f" {piece}"
            elif piece:
                found.append(piece)
        found.append("")  # a sentence does not go on in the next paragraph
    return [one for one in found if one]
