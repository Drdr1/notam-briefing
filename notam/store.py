"""An in-memory set of NOTAMs with the lookups the briefing and the assistant need."""
from __future__ import annotations

from datetime import datetime

from .parse import Notam, parse
from .plain import SEVERITY_NAMES, classify, plain


def describe(n: Notam, at: datetime | None = None) -> dict:
    category, severity = classify(n)
    out = {
        "id": n.id,
        "location": n.location,
        "keyword": n.keyword,
        "category": category,
        "severity": SEVERITY_NAMES[severity],
        "severity_rank": severity,
        "plain": plain(n),
        "raw": n.raw,
        "start": n.start.isoformat(),
        "end": n.end.isoformat() if n.end else None,
        "end_estimated": n.end_estimated,
    }
    if at is not None:
        out["status"] = "active" if n.active_at(at) else ("upcoming" if n.start > at else "expired")
    return out


class NotamStore:
    def __init__(self, notams: list[Notam]):
        self._by_id = {n.id: n for n in notams}

    @classmethod
    def from_text(cls, raws: list[str]) -> "NotamStore":
        return cls([parse(r) for r in raws])

    def __len__(self) -> int:
        return len(self._by_id)

    def ids(self) -> set[str]:
        return set(self._by_id)

    def get(self, notam_id: str) -> Notam | None:
        return self._by_id.get(" ".join(notam_id.upper().split()))

    def search(
        self,
        location: str | None = None,
        keyword: str | None = None,
        at: datetime | None = None,
        window_hours: float = 0,
        text: str | None = None,
    ) -> list[Notam]:
        """Notices in effect at `at`, plus those starting within `window_hours` after it.

        With no `at`, time is not filtered. Results are ordered most severe first.
        """
        found = []
        for n in self._by_id.values():
            if location and n.location != location.upper():
                continue
            if keyword and n.keyword != keyword.upper():
                continue
            if text and text.upper() not in n.raw:
                continue
            if at is not None and not (n.active_at(at) or n.starts_within(at, window_hours)):
                continue
            found.append(n)
        return sorted(found, key=lambda n: (-classify(n)[1], n.start, n.id))


def briefing(store: NotamStore, location: str, at: datetime, window_hours: float = 24) -> dict:
    items = [describe(n, at) for n in store.search(location=location, at=at, window_hours=window_hours)]
    return {
        "location": location.upper(),
        "at": at.isoformat(),
        "window_hours": window_hours,
        "counts": {
            "active": sum(i["status"] == "active" for i in items),
            "upcoming": sum(i["status"] == "upcoming" for i in items),
            "high": sum(i["severity"] == "high" for i in items),
        },
        "items": items,
    }
