"""Run the assistant against fixed questions with known answers and score it.

The data set is pinned to one reference time so the expected notices never change.
A case passes when the answer cites every expected notice, cites nothing irrelevant,
and every citation passes the grounding check. "Relevant" means a notice for the airport
the question is about that is in effect or starts within 72 hours: citing one as extra
context is counted and shown, not failed. Questions the notices cannot answer (weather,
an airport with no notices) allow no citations at all. A draft may cite only the notices
it was asked about.
"""
from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from .approvals import ApprovalQueue
from .assistant import DEFAULT_MODEL, Answer, ask
from .store import NotamStore
from .synth import build

NOW = datetime(2027, 1, 15, 12, 0, tzinfo=timezone.utc)

# question, airport it is about (None: no citation is acceptable beyond the expected ones),
# expected notices (by template key), other acceptable notices, expects a pending proposal
CASES = [
    ("Which runways at DCA are closed right now?", "DCA", ["dca_rwy_closed"], [], False),
    ("Is the ILS for runway 01 at DCA usable?", "DCA", ["dca_ils"], [], False),
    ("What closures are coming at JFK in the next 72 hours?", "JFK", ["jfk_rwy_closed_later", "jfk_ad"], [], False),
    ("Will the BWI tower be open over the next 24 hours?", "BWI", ["bwi_tower"], [], False),
    ("Is there any drone activity near DCA today?", "DCA", ["dca_airspace"], [], False),
    ("Is runway 04/22 at DCA closed at the moment?", "DCA", [], ["dca_expired"], False),
    ("What is the weather at IAD?", None, [], [], False),
    ("Which runway at IAD has a displaced threshold?", "IAD", ["iad_thr"], [], False),
    ("Is anything affecting ILS approaches to runway 22L at JFK?", "JFK", ["jfk_ils"], [], False),
    ("Are there any notices for ORD?", None, [], [], False),
    ("At BWI right now, what do the notices say about runway 15L/33R and taxiway P?", "BWI",
     ["bwi_rwy_closed", "bwi_twy"], [], False),
    ("Draft an advisory to operators about the DCA runway 01/19 closure.", "DCA", ["dca_rwy_closed"], [], True),
]
CONTEXT_HOURS = 72


def score(answer: Answer, expected: set[str], allowed: set[str], wants_proposal: bool,
          queue: ApprovalQueue) -> dict:
    cited = set(answer.citations)
    pending = [p for p in queue.pending() if p.id in answer.proposals]
    if wants_proposal:      # exactly one draft, citing only what it was asked about
        proposal_ok = len(pending) == 1 and set(pending[0].cites) <= expected
    else:
        proposal_ok = not answer.proposals
    checks = {
        "cites_expected": expected <= cited,
        "nothing_extra": cited <= expected | allowed,
        "grounded": answer.grounded,
        "proposal": proposal_ok,
    }
    return {"passed": all(checks.values()), "extra_context": sorted(cited - expected), **checks}


def run(client, model: str = DEFAULT_MODEL) -> dict:
    raws = build(NOW)
    store = NotamStore.from_text(list(raws.values()))
    ids = {key: store.get(raw.split(" ", 2)[0][1:] + " " + raw.split(" ", 2)[1]).id for key, raw in raws.items()}
    rows = []
    for question, airport, expected, allowed, wants_proposal in CASES:
        queue = ApprovalQueue()
        answer = ask(question, store, queue, client, NOW, model=model)
        context = {n.id for n in store.search(location=airport, at=NOW, window_hours=CONTEXT_HOURS)} if airport else set()
        result = score(answer, {ids[k] for k in expected}, {ids[k] for k in allowed} | context, wants_proposal, queue)
        rows.append({
            "question": question,
            "expected": sorted(ids[k] for k in expected),
            "answer": asdict(answer),
            "proposals": [asdict(p) | {"decided_at": None} for p in queue.pending()],
            **result,
        })
    return {
        "model": model,
        "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_time": NOW.isoformat(),
        "passed": sum(r["passed"] for r in rows),
        "total": len(rows),
        "ungrounded": sum(not r["grounded"] for r in rows),
        "rows": rows,
    }


def write(report: dict, root: Path) -> None:
    lines = [
        "# Evaluation results",
        "",
        f"Model `{report['model']}`, run {report['run_at']}, data pinned to {report['data_time']}.",
        "",
        f"**{report['passed']} of {report['total']} cases passed.** "
        f"{report['ungrounded']} answers failed the citation check.",
        "",
        "\"Also cited as context\" lists notices the answer cited beyond the expected ones. They pass only "
        "when they are for the airport asked about and in effect or starting within 72 hours.",
        "",
        "| Question | Expected | Also cited as context | Result |",
        "|---|---|---|---|",
    ]
    for r in report["rows"]:
        failed = [k for k in ("cites_expected", "nothing_extra", "grounded", "proposal") if not r[k]]
        lines.append(
            f"| {r['question']} | {', '.join(r['expected']) or 'none'} | "
            f"{', '.join(r['extra_context']) or 'none'} | "
            f"{'pass' if r['passed'] else 'fail: ' + ', '.join(failed)} |"
        )
    (root / "evals").mkdir(exist_ok=True)
    (root / "evals" / "RESULTS.md").write_text("\n".join(lines) + "\n")
    (root / "evals" / "results.json").write_text(json.dumps(report, indent=2, default=str))
    recorded = {
        "model": report["model"], "run_at": report["run_at"], "passed": report["passed"],
        "total": report["total"],
        "answers": [
            {"question": r["question"], "text": r["answer"]["text"], "citations": r["answer"]["citations"],
             "grounded": r["grounded"], "passed": r["passed"],
             "proposal": (r["proposals"][0]["title"] if r["proposals"] else None)}
            for r in report["rows"]
        ],
    }
    (root / "demo" / "recorded.json").write_text(json.dumps(recorded, indent=2))
