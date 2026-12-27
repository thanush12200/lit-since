"""Do the pages really say what answers/lights.json quotes?

Every page is opened once, slowly and only when the site allows it. Spaces, quotation marks, hyphens and
capitals may look different on the page, every word has to be there.
"""

import json
import re
import shutil
import subprocess
import time
import unicodedata
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import requests

NAME = "quote-check"
AGENT = {"User-Agent": f"Mozilla/5.0 (compatible; {NAME}/1.0)"}
PAUSE = 4  # seconds between two questions to the same site
MOST = 15_000_000  # bytes of a page
LEFT_OUT = 200  # signs at most that a "\u2026" stands for. More than a row of a table is another part of the page

BLOCKS = {
    *("article", "blockquote", "br", "dd", "div", "dt", "figcaption", "h1", "h2", "h3", "h4", "h5", "h6"),
    *("li", "ol", "p", "section", "table", "td", "th", "title", "tr", "ul"),
}
SKIPPED = {"noscript", "script", "style", "svg", "template"}
# Many papers keep the article only here, for the search engines
FOR_MACHINES = re.compile(r"<script[^>]+ld\+json[^>]*>(.*?)</script>", re.DOTALL)
TEXTS = re.compile(r'"(?:articleBody|description|headline)"\s*:\s*"((?:[^"\\]|\\.)*)"')
SIGNS = str.maketrans(
    {
        **dict.fromkeys("\u2018\u2019", "'"),
        **dict.fromkeys("\u201c\u201d", '"'),
        **dict.fromkeys("\u2010\u2011\u2012\u2013\u2014", "-"),  # hyphens and dashes
        **dict.fromkeys("\u00ad\u200b\u200c\u200d\ufeff"),  # signs that nobody sees
    }
)


class Closed(Exception):
    """A page that does not open, with the reason."""


class _Reader(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.words, self.skipped = [], 0

    def handle_starttag(self, tag, attributes):
        if tag in SKIPPED:
            self.skipped += 1
        elif tag in BLOCKS:
            self.words.append("\n")
        about = dict(attributes)
        if tag == "meta" and "description" in (about.get("name") or about.get("property") or ""):
            self.words.append(f"\n{about.get('content') or ''}\n")

    def handle_endtag(self, tag):
        if tag in SKIPPED and self.skipped:
            self.skipped -= 1
        elif tag in BLOCKS:
            self.words.append("\n")

    def handle_data(self, data):
        if not self.skipped:
            self.words.append(data)


def text_of(content: bytes, kind: str) -> str:
    """The words of a page."""
    if b"%PDF-" in content[:1024]:
        return _pdf(content)
    told = re.search(r'charset=["\']?([\w-]+)', f"{kind} {content[:3000].decode('latin1')}")
    try:
        raw = content.decode(told.group(1) if told else "utf8", "replace")
    except LookupError:
        raw = content.decode("utf8", "replace")
    hidden = [text for block in FOR_MACHINES.findall(raw) for text in TEXTS.findall(block)]
    return "\n".join([_words(raw), *(_words(_decoded(text)) for text in hidden)])


def _pdf(content: bytes) -> str:
    if not shutil.which("pdftotext"):
        raise Closed("a PDF needs the program pdftotext")
    try:
        done = subprocess.run(["pdftotext", "-q", "-", "-"], input=content, capture_output=True, timeout=90, check=False)
    except subprocess.TimeoutExpired:
        raise Closed("the PDF takes too long") from None
    return done.stdout.decode("utf8", "replace")


def _words(raw: str) -> str:
    reader = _Reader()
    reader.feed(raw)
    reader.close()
    return "".join(reader.words)


def _decoded(text: str) -> str:
    """A text out of JSON. Some papers write it a little wrong."""
    try:
        return json.loads(f'"{text}"', strict=False)
    except ValueError:
        return re.sub(r"\\(.)", lambda sign: {"n": "\n"}.get(sign[1], sign[1]), text)


def plain(words: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", words).translate(SIGNS).split()).casefold()


def says(page: str, quote: str) -> bool:
    """Whether the words are there. A "\u2026" stands for a few others between them, such as the columns of a table."""
    parts = (re.escape(plain(part)) for part in quote.split("\u2026"))
    return re.search(f".{{0,{LEFT_OUT}}}?".join(parts), plain(page)) is not None


def check(answers: list[dict], session=requests, sleep=time.sleep) -> dict[str, list[str]]:
    """What is wrong with the quotes of each answer."""
    web, wrong = _Web(session, sleep), {}
    for answer in answers:
        for number, source in enumerate(answer["sources"], 1):
            try:
                problem = None if says(web.read(source["url"]), source["quote"]) else "the page does not say this"
            except Closed as reason:
                problem = f"the page does not open ({reason})"
            if problem:
                wrong.setdefault(f"{answer['id']} {answer['name']}", []).append(f"source {number}: {problem}")
    return wrong


class _Web:
    """Opens each page once."""

    def __init__(self, session, sleep):
        self.session, self.sleep = session, sleep
        self.pages, self.rules, self.asked = {}, {}, {}

    def read(self, url: str) -> str:
        if url not in self.pages:
            try:
                self.pages[url] = self._open(url)
            except Closed as reason:
                self.pages[url] = reason
        if isinstance(self.pages[url], Closed):
            raise self.pages[url]
        return self.pages[url]

    def _open(self, url: str) -> str:
        site = urlsplit(url).netloc
        if site not in self.rules:
            rules = RobotFileParser()
            code, _, words = self._get(urljoin(url, "/robots.txt"), site)
            rules.parse(words.decode("utf8", "replace").splitlines() if code == 200 else [])
            self.rules[site] = rules
        if not self.rules[site].can_fetch(NAME, url):
            raise Closed("robots.txt does not allow it")
        code, kind, content = self._get(url, site)
        if code != 200:
            raise Closed(f"HTTP {code}")
        return text_of(content, kind)

    def _get(self, url: str, site: str) -> tuple[int, str, bytes]:
        """What the site answers: a number like 200, the kind of the page, and the page."""
        self.sleep(max(0, self.asked.get(site, 0) + PAUSE - time.monotonic()))
        content = b""
        try:
            with self.session.get(url, headers=AGENT, timeout=40, stream=True) as page:
                for piece in page.iter_content(100_000):
                    content += piece
                    if len(content) > MOST:
                        raise Closed("it is too large")
                return page.status_code, page.headers.get("content-type", ""), content
        except requests.RequestException as error:
            raise Closed(type(error).__name__) from None
        finally:
            self.asked[site] = time.monotonic()
