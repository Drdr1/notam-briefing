"""Parse FAA domestic-format NOTAMs into structured records.

Format handled (NOTAM D):

    !DCA 01/045 DCA RWY 01/19 CLSD 2701151200-2701151800

    !<accountability> <MM/NNN> <location> <KEYWORD> <text> <start>-<end>

Times are UTC, YYMMDDHHMM. The end may carry EST (estimated) or be PERM.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone

KEYWORDS = ("RWY", "TWY", "APRON", "AD", "OBST", "NAV", "COM", "SVC", "AIRSPACE")

_HEAD = re.compile(
    r"^!(?P<acct>[A-Z0-9]{3,4}) (?P<num>\d{2}/\d{3}) (?P<loc>[A-Z0-9]{3,4}) (?P<rest>.+)$"
)
_TIMES = re.compile(r"(?:^| )(?P<start>\d{10})-(?P<end>\d{10}(?:EST)?|PERM)$")


class NotamError(ValueError):
    """The text is not a NOTAM this parser understands. The message says why."""


@dataclass(frozen=True)
class Notam:
    id: str                 # "DCA 01/045": accountability + number
    accountability: str
    number: str
    location: str
    keyword: str            # one of KEYWORDS, or "OTHER"
    body: str               # text after the keyword, without the times
    start: datetime
    end: datetime | None    # None when permanent
    end_estimated: bool
    raw: str

    @property
    def permanent(self) -> bool:
        return self.end is None

    def active_at(self, t: datetime) -> bool:
        return self.start <= t and (self.end is None or t < self.end)

    def starts_within(self, t: datetime, hours: float) -> bool:
        return 0 < (self.start - t).total_seconds() <= hours * 3600


def _time(stamp: str) -> datetime:
    try:
        return datetime.strptime(stamp, "%y%m%d%H%M").replace(tzinfo=timezone.utc)
    except ValueError:
        raise NotamError(f"'{stamp}' is not a valid YYMMDDHHMM time") from None


def parse(text: str) -> Notam:
    raw = " ".join(text.upper().split())
    head = _HEAD.match(raw)
    if not head:
        raise NotamError(
            "expected '!<accountability> <MM/NNN> <location> <text> <start>-<end>'"
        )
    rest = head["rest"]
    times = _TIMES.search(rest)
    if not times:
        raise NotamError("no validity period at the end (YYMMDDHHMM-YYMMDDHHMM, EST or PERM)")
    start = _time(times["start"])
    end_text = times["end"]
    estimated = end_text.endswith("EST")
    end = None if end_text == "PERM" else _time(end_text[:10])
    if end is not None and end <= start:
        raise NotamError("the end time is not after the start time")

    content = rest[: times.start()].strip()
    if not content:
        raise NotamError("there is no text between the location and the validity period")
    first, _, remainder = content.partition(" ")
    if first in KEYWORDS:
        keyword, body = first, remainder
    else:
        keyword, body = "OTHER", content
    return Notam(
        id=f"{head['acct']} {head['num']}",
        accountability=head["acct"],
        number=head["num"],
        location=head["loc"],
        keyword=keyword,
        body=body,
        start=start,
        end=end,
        end_estimated=estimated,
        raw=raw,
    )
