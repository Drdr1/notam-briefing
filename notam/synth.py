"""Synthetic NOTAMs for the demo and the tests.

Every notice here is invented. Airport and runway identifiers are real so the text
reads like the real thing, but none of this describes actual conditions and it must
not be used for flight planning or operations.

Times are offsets in hours from a reference time, so the demo always has notices that
are active now, some starting soon and some already expired.
"""
from __future__ import annotations

from datetime import datetime, timedelta

# key, accountability/location, number, text, start offset (h), duration (h) or None for PERM, estimated end
TEMPLATES = [
    ("dca_rwy_closed", "DCA", 41, "RWY 01/19 CLSD", -2, 8, False),
    ("dca_rwy_closed_later", "DCA", 42, "RWY 15/33 CLSD", 20, 6, False),
    ("dca_ils", "DCA", 43, "NAV ILS RWY 01 LOC U/S", -30, 72, True),
    ("dca_twy", "DCA", 44, "TWY K CLSD BTN TWY J AND TWY N", -5, 30, False),
    ("dca_crane", "DCA", 45, "OBST CRANE 240FT AGL 0.6NM NORTH OF AD LGTD", -100, 400, False),
    ("dca_papi", "DCA", 46, "RWY 19 PAPI U/S", -12, 48, True),
    ("dca_airspace", "DCA", 47, "AIRSPACE UAS WI AREA DEFINED AS 1NM RADIUS OF DCA SFC-400FT AGL", 4, 3, False),
    ("dca_expired", "DCA", 38, "RWY 04/22 CLSD", -60, 12, False),
    ("dca_atis", "DCA", 48, "COM ATIS FREQ 132.65 U/S", -1, 5, True),
    ("iad_rwy_closed", "IAD", 112, "RWY 01C/19C CLSD", -6, 20, False),
    ("iad_vor", "IAD", 113, "NAV VOR U/S", -200, None, False),
    ("iad_twy", "IAD", 114, "TWY Z CLSD", 10, 12, False),
    ("iad_thr", "IAD", 115, "RWY 12 THR DSPLCD 500FT", -48, 240, False),
    ("iad_apron", "IAD", 116, "APRON CARGO 3 CLSD", -3, 9, False),
    ("iad_tower_light", "IAD", 117, "OBST TOWER LGT U/S 3NM WEST OF AD", -20, 120, True),
    ("iad_expired", "IAD", 109, "RWY 01R/19L CLSD", -90, 24, False),
    ("iad_als", "IAD", 118, "RWY 01R ALS U/S", 30, 10, False),
    ("bwi_tower", "BWI", 71, "SVC TWR CLSD", 14, 5, False),
    ("bwi_rwy_wip", "BWI", 72, "RWY 10/28 WIP ADJ SOUTH SIDE", -8, 16, False),
    ("bwi_rwy_closed", "BWI", 73, "RWY 15L/33R CLSD", -1, 4, True),
    ("bwi_dme", "BWI", 74, "NAV DME U/S", 2, 6, False),
    ("bwi_twy", "BWI", 75, "TWY P CLSD", -40, 80, False),
    ("bwi_airspace", "BWI", 76, "AIRSPACE UAS WI AREA DEFINED AS 2NM RADIUS OF BWI SFC-300FT AGL DLY", 40, 4, False),
    ("bwi_expired", "BWI", 69, "NAV ILS RWY 10 GP U/S", -70, 30, False),
    ("jfk_rwy_closed", "JFK", 201, "RWY 13L/31R CLSD", -4, 10, False),
    ("jfk_rwy_closed_perm", "JFK", 202, "TWY KK CLSD", -500, None, False),
    ("jfk_ils", "JFK", 203, "NAV ILS RWY 22L GP U/S", -10, 36, True),
    ("jfk_reil", "JFK", 204, "RWY 04R REIL U/S", -15, 60, False),
    ("jfk_crane", "JFK", 205, "OBST CRANE 310FT AGL 1.2NM EAST OF AD LGTD", -300, 900, False),
    ("jfk_rwy_closed_later", "JFK", 206, "RWY 04L/22R CLSD", 26, 8, False),
    ("jfk_ad", "JFK", 207, "AD AP CLSD TO ALL ACFT EXC PPR", 60, 3, False),
    ("jfk_expired", "JFK", 198, "RWY 13R/31L CLSD", -80, 20, False),
    ("jfk_com", "JFK", 208, "COM ATIS FREQ 128.72 U/S", 3, 4, True),
]

AIRPORTS = {
    "DCA": "Washington National",
    "IAD": "Washington Dulles",
    "BWI": "Baltimore/Washington",
    "JFK": "New York Kennedy",
}


def build(now: datetime) -> dict[str, str]:
    """Return {key: raw NOTAM text}, with times placed around `now` (rounded to the hour)."""
    base = now.replace(minute=0, second=0, microsecond=0)
    out = {}
    for key, loc, number, text, offset, duration, estimated in TEMPLATES:
        start = base + timedelta(hours=offset)
        if duration is None:
            end = "PERM"
        else:
            end = f"{start + timedelta(hours=duration):%y%m%d%H%M}" + ("EST" if estimated else "")
        out[key] = f"!{loc} {start:%m}/{number:03d} {loc} {text} {start:%y%m%d%H%M}-{end}"
    return out
