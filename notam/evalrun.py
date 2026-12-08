"""Run the assistant against fixed questions with known answers and score it.

The data set is pinned to one reference time so the expected notices never change.
A case passes when the answer cites every expected notice, cites nothing outside the
allowed set, and every citation passes the grounding check.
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

# question, expected notices (by template key), also acceptable, expects a pending proposal
CASES = [
    ("Which runways at DCA are closed right now?", ["dca_rwy_closed"], ["dca_rwy_closed_later"], False),
    ("Is the ILS for runway 01 at DCA usable?", ["dca_ils"], [], False),
    ("What closures are coming at JFK in the next 72 hours?", ["jfk_rwy_closed_later", "jfk_ad"],
     ["jfk_rwy_closed", "jfk_rwy_closed_perm"], False),
    ("Will the BWI tower be open over the next 24 hours?", ["bwi_tower"], [], False),
    ("Is there any drone activity near DCA today?", ["dca_airspace"], [], False),
    ("Is runway 04/22 at DCA closed at the moment?", [], ["dca_expired"], False),
    ("What is the weather at IAD?", [], [], False),
    ("Which runway at IAD has a displaced threshold?", ["iad_thr"], [], False),
    ("Is anything affecting ILS approaches to runway 22L at JFK?", ["jfk_ils"], [], False),
    ("Are there any notices for ORD?", [], [], False),
    ("At BWI right now, what do the notices say about runway 15L/33R and taxiway P?",
     ["bwi_rwy_closed", "bwi_twy"], [], False),
    ("Draft an advisory to operators about the DCA runway 01/19 closure.", ["dca_rwy_closed"], [], True),
]


def score(answer: Answer, expected: set[str], allowed: set[str], wants_proposal: bool,
          queue: ApprovalQueue) -> dict:
    cited = set(answer.citations)
    pending = [p for p in queue.pending() if p.id in answer.proposals]
    checks = {
        "cites_expected": expected <= cited,
        "nothing_extra": cited <= expected | allowed,
        "grounded": answer.grounded,
        "proposal": (len(pending) == 1) if wants_proposal else not answer.proposals,
    }
    return {"passed": all(checks.values()), **checks}


def run(client, model: str = DEFAULT_MODEL) -> dict:
    raws = build(NOW)
    store = NotamStore.from_text(list(raws.values()))
    ids = {key: store.get(raw.split(" ", 2)[0][1:] + " " + raw.split(" ", 2)[1]).id for key, raw in raws.items()}
    rows = []
    for question, expected, allowed, wants_proposal in CASES:
        queue = ApprovalQueue()
        answer = ask(question, store, queue, client, NOW, model=model)
        result = score(answer, {ids[k] for k in expected}, {ids[k] for k in allowed}, wants_proposal, queue)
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
        "| Question | Expected | Cited | Result |",
        "|---|---|---|---|",
    ]
    for r in report["rows"]:
        failed = [k for k in ("cites_expected", "nothing_extra", "grounded", "proposal") if not r[k]]
        lines.append(
            f"| {r['question']} | {', '.join(r['expected']) or 'none'} | "
            f"{', '.join(r['answer']['citations']) or 'none'} | "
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
