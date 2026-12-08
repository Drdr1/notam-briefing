"""Turn a parsed NOTAM into plain language and an operational severity.

Both are rule-based and deterministic: the same notice always reads the same way,
and no model is involved. The original text is always kept beside the plain version.
"""
from __future__ import annotations

from datetime import datetime

from .parse import Notam

CONTRACTIONS = {
    "RWY": "runway", "TWY": "taxiway", "APRON": "apron", "AD": "airport", "AP": "airport",
    "OBST": "obstacle", "NAV": "navigation aid", "COM": "communications", "SVC": "service",
    "AIRSPACE": "airspace", "CLSD": "closed", "U/S": "out of service", "OTS": "out of service",
    "UNAVBL": "unavailable", "AVBL": "available", "WIP": "work in progress",
    "BTN": "between", "EXC": "except", "LGT": "lights", "LGTD": "lighted",
    "LOC": "localizer", "GP": "glide path", "APCH": "approach", "DEP": "departure",
    "ARR": "arrival", "ALS": "approach lighting system", "REIL": "runway end identifier lights",
    "TWR": "tower", "ACFT": "aircraft", "FT": "ft", "AGL": "above ground level",
    "MSL": "above mean sea level", "SFC": "surface", "NM": "nautical miles",
    "RADIUS": "radius", "DLY": "daily", "FREQ": "frequency", "OPS": "operations",
    "PPR": "prior permission required", "MAINT": "maintenance", "CONST": "construction",
    "EQUIP": "equipment", "ADJ": "adjacent to", "THR": "threshold", "DSPLCD": "displaced",
    "TKOF": "takeoff", "LDG": "landing", "DIST": "distance", "UAS": "unmanned aircraft",
    "WI": "within", "AREA": "area", "DEFINED": "defined", "AS": "as", "OF": "of",
    "NORTH": "north", "SOUTH": "south", "EAST": "east", "WEST": "west", "AND": "and",
    "TO": "to", "FOR": "for", "ALL": "all", "TEMPO": "temporarily", "HR": "hours",
    "ATIS": "ATIS", "ILS": "ILS", "DME": "DME", "VOR": "VOR", "PAPI": "PAPI",
    "VORTAC": "VORTAC", "RNAV": "RNAV", "GPS": "GPS",
}

SEVERITY_NAMES = {3: "high", 2: "medium", 1: "low"}


def _word(token: str, keep: set[str]) -> str:
    core = token.rstrip(".,")
    tail = token[len(core):]
    if core in CONTRACTIONS:
        return CONTRACTIONS[core] + tail
    if core in keep or not core.isalpha() or len(core) <= 3:
        return token            # designators, identifiers and numbers stay as written
    return core.lower() + tail


def _when(n: Notam) -> str:
    def stamp(t: datetime) -> str:
        return f"{t.day} {t:%b} {t:%H:%M}"

    if n.end is None:
        return f"From {stamp(n.start)} UTC, permanent."
    note = " (end time estimated)" if n.end_estimated else ""
    return f"From {stamp(n.start)} to {stamp(n.end)} UTC{note}."


def plain(n: Notam) -> str:
    keep = {n.location, n.accountability}
    tokens = ([] if n.keyword == "OTHER" else [n.keyword]) + n.body.split()
    words = [_word(t, keep) for t in tokens]
    words = [w for i, w in enumerate(words) if i == 0 or w != words[i - 1]]   # "AD AP" reads as one word
    text = " ".join(words)
    text = text[:1].upper() + text[1:]
    return f"{text.rstrip('.')}. {_when(n)}"


def classify(n: Notam) -> tuple[str, int]:
    """Return (category, severity). Severity: 3 high, 2 medium, 1 low."""
    words = set(n.body.replace(",", " ").split())
    closed = "CLSD" in words
    out = bool(words & {"U/S", "OTS", "UNAVBL"})
    if n.keyword == "AD":
        return ("airport closed", 3) if closed else ("airport", 2)
    if n.keyword == "RWY":
        if closed:
            return "runway closed", 3
        if words & {"DSPLCD", "TKOF", "LDG"}:
            return "runway distance change", 2
        return ("runway lighting or aid out", 2) if out else ("runway", 1)
    if n.keyword == "NAV":
        return ("navigation aid out", 2) if out else ("navigation aid", 1)
    if n.keyword == "AIRSPACE":
        return "airspace restriction or activity", 2
    if n.keyword == "SVC":
        return ("tower closed", 3) if closed and "TWR" in words else ("service", 1)
    if n.keyword == "TWY":
        return ("taxiway closed", 1) if closed else ("taxiway", 1)
    if n.keyword == "OBST":
        return "obstacle", 1
    if n.keyword == "COM":
        return "communications", 1
    if n.keyword == "APRON":
        return "apron", 1
    return "other", 1
