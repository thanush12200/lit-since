"""Comparing names of places. Nothing here makes a name: it only says whether two of them agree."""

import re
import unicodedata
from difflib import SequenceMatcher
from functools import cache

# English letters for the same Indian sound, in this order
_SAME = (
    *(("ksh", "ks"), ("chch", "c"), ("chh", "c"), ("cch", "c"), ("ch", "c"), ("sh", "s"), ("zh", "l"), ("th", "t")),
    *(("dh", "d"), ("bh", "b"), ("gh", "g"), ("kh", "k"), ("ph", "p"), ("jh", "j"), ("ck", "k"), ("q", "k")),
    *(("x", "ks"), ("w", "v"), ("ee", "i"), ("oo", "u"), ("ou", "u"), ("au", "o"), ("ai", "e"), ("y", "i")),
    *(("z", "j"), ("f", "p"), ("dge", "je")),
)
LANGUAGES = {"kannada": 0x0C80, "hindi": 0x0900}  # and where their letters begin
# "District" and its parts: such a name belongs to an area, not to the town
_AREAS = {"ज़िला", "जिला", "तहसील", "तालुका", "तालुक", "मण्डल", "मंडल", "क्षेत्र", "ಜಿಲ್ಲೆ", "ತಾಲ್ಲೂಕು", "ತಾಲೂಕು", "ತಾಲುಕು"}
# Consonants from the first letter KA on. Both scripts have the same order. A Y sounds like a vowel here
_CONSONANTS = dict(enumerate("kkggnccjjnttddnttddnnppbbm rrlllvsssh", 0x15))
_CONSONANTS |= {0x01: "n", 0x02: "n", 0x58: "k", 0x59: "k", 0x5A: "g", 0x5B: "j", 0x5C: "r", 0x5D: "r", 0x5E: "p"}


def plain(name: str) -> str:
    """The name without accents. Empty when it is not written in Latin letters."""
    letters = "".join(c for c in unicodedata.normalize("NFD", name) if not unicodedata.combining(c))
    letters = re.sub("[\u2018\u2019]", "'", letters)
    return " ".join(letters.replace("?", " ").split()) if letters.isascii() else ""


@cache
def sound(name: str) -> str:
    """The same text for different ways to write a sound: Thiruvalam and Tiruvalam, Bhilwara and Bhīlwāra."""
    letters = re.sub("[^a-z]", "", plain(name).lower())
    letters = re.sub("c(?=[aouklrt])", "k", letters)  # Calicut
    for written, spoken in _SAME:
        letters = letters.replace(written, spoken)
    return re.sub(r"(.)\1+", r"\1", letters)


@cache
def alike(one: str, other: str) -> float:
    """From 0 to 1. Spellings of one town are above 0.85, but so are some pairs of different towns."""
    a, b = sound(one), sound(other)
    if not a or not b:
        return 0.0
    return 1.0 if a == b else SequenceMatcher(None, a, b, autojunk=False).ratio()


def in_script(name: str | None, language: str) -> str:
    """The name if it is written in the script of the language, without any remark. Otherwise empty.

    Wikidata often puts the district behind a comma: that part is left out.
    """
    name = " ".join(unicodedata.normalize("NFC", name or "").split(",")[0].split())
    start = LANGUAGES[language]
    # The first 101 signs of each block are letters, then come punctuation and digits. 200C and 200D join letters
    letters = f"[{chr(start)}-{chr(start + 0x63)}{chr(start + 0x70)}-{chr(start + 0x7F)}\u200c\u200d]+"
    return name if re.fullmatch(rf"{letters}([ .-]{letters})*", name) and not _AREAS & set(name.split()) else ""


def same_sound(name: str, spellings: list[str]) -> bool:
    """Whether a Hindi or Kannada name can belong to a town with these English spellings.

    Only consonants are compared, and only roughly. It finds the name of another place, not a typing error.
    """
    return _likeness(name, spellings) >= 0.5


def has_remark(name: str, english: str, spellings: list[str]) -> bool:
    """Whether a Hindi or Kannada name says more than the town: its temple, its station, its district.

    Such a name has more words than the English one, and is closer to one of the spellings without its
    first or its last words.
    """
    words = re.split("[ .-]+", name)
    if len(words) <= len(re.split("[ .-]+", english)):
        return False
    parts = [words[:i] for i in range(1, len(words))] + [words[i:] for i in range(1, len(words))]
    whole = _likeness(name, spellings)
    return any(_likeness(" ".join(part), spellings) > whole for part in parts)


def _likeness(name: str, spellings: list[str]) -> float:
    """From 0 to 1, by the consonants."""
    name = re.sub("[\u0921\u0922]\u093c", "\u0930", name)  # a dot below makes the letter D an R
    spoken = _short("".join(_CONSONANTS.get(ord(c) & 0x7F, "") for c in name if c >= "\u0900"))
    written = [_short(re.sub("[aeiou]", "", sound(spelling))) for spelling in spellings]
    return max((SequenceMatcher(None, spoken, one, autojunk=False).ratio() for one in written), default=0)


def _short(letters: str) -> str:
    return re.sub(r"(.)\1+", r"\1", letters.replace(" ", ""))
