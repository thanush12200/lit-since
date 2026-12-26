"""Distances on the ground, and finding what lies near a position."""

from collections.abc import Iterable
from math import cos, radians

import numpy as np

KM = 111.2  # in a degree of latitude


class Around:
    """Finds what lies near a position."""

    def __init__(self, things: Iterable, where=lambda thing: (thing.lat, thing.lon)):
        self.things = sorted(things, key=where)
        self.places = np.array([where(thing) for thing in self.things], float).reshape(-1, 2)

    def __call__(self, lat: float, lon: float, km: float) -> list[tuple[float, object]]:
        """Everything up to this many km away, each with its distance. The nearest comes first."""
        first, last = np.searchsorted(self.places[:, 0], (lat - km / KM, lat + km / KM))
        steps = (self.places[first:last] - (lat, lon)) * (KM, KM * cos(radians(lat)))
        far = np.hypot(*steps.T)
        near = np.flatnonzero(far <= km)
        return [(float(far[n]), self.things[first + n]) for n in near[np.argsort(far[near], kind="stable")]]


def distance(one: dict, other: dict) -> float:
    """In km, from one thing with `lat` and `lon` to another."""
    return float(np.hypot(one["lat"] - other["lat"], (one["lon"] - other["lon"]) * cos(radians(one["lat"]))) * KM)
