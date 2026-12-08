"""Entry points the browser demo calls (through Pyodide). Everything returns JSON text."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from .parse import NotamError, parse
from .store import NotamStore, briefing, describe
from .synth import AIRPORTS, build


def _now(iso: str) -> datetime:
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(timezone.utc)


def airports() -> str:
    return json.dumps(AIRPORTS)


def briefing_json(location: str, now_iso: str, hours: float) -> str:
    now = _now(now_iso)
    store = NotamStore.from_text(list(build(now).values()))
    return json.dumps(briefing(store, location, now, hours))


def decode_json(raw: str, now_iso: str) -> str:
    try:
        return json.dumps({"ok": True, "notam": describe(parse(raw), _now(now_iso))})
    except NotamError as e:
        return json.dumps({"ok": False, "error": str(e)})
