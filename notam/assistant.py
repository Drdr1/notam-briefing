"""Question answering over NOTAMs with Claude, with two guard rails enforced in code.

1. Citations are checked. Every notice id the model cites must exist and must have been
   returned by a tool call in this conversation. An answer that fails is marked
   ungrounded and the problems are listed, whatever the text says.
2. The model cannot send anything. `propose_action` only adds a proposal to the
   approval queue (see approvals.py).
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from datetime import datetime

from .approvals import ApprovalQueue
from .store import NotamStore, describe

DEFAULT_MODEL = os.environ.get("NOTAM_MODEL", "claude-sonnet-5-5")
CITATION = re.compile(r"\[([A-Z0-9]{3,4} \d{2}/\d{3})\]")

SYSTEM = """You answer questions from airspace operations staff using NOTAMs.

Rules:
- Use only what the tools return. Do not use outside knowledge about airports or conditions.
- After every statement taken from a notice, cite its id in square brackets, like [DCA 01/045].
- If the notices do not answer the question, say so in one sentence and cite nothing.
- Give times in UTC as the notices do. Say when an end time is estimated.
- Never say a runway, aid or airspace is safe or usable. Say what the notices state.
- Answer what was asked first. You may add a related notice for the same airport when staff
  would want to know it, in a separate sentence that says it is additional.
- A draft covers only what the user asked it to cover. Mention related notices in your reply,
  not in the draft, and cite in the draft only the notices it is about.
- You cannot send or publish anything. To prepare an advisory or message, call
  propose_action. It goes to a person for approval; tell the user it is waiting for approval.
- Keep answers short and plain.

The current time is {now} UTC."""

TOOLS = [
    {
        "name": "search_notams",
        "description": "Find NOTAMs. Returns notices in effect at the given time plus those "
        "starting within window_hours after it, most severe first.",
        "input_schema": {
            "type": "object",
            "properties": {
                "location": {"type": "string", "description": "Airport identifier, e.g. DCA"},
                "keyword": {
                    "type": "string",
                    "enum": ["RWY", "TWY", "APRON", "AD", "OBST", "NAV", "COM", "SVC", "AIRSPACE"],
                },
                "at": {"type": "string", "description": "ISO time (UTC). Defaults to the current time."},
                "window_hours": {"type": "number", "description": "Also include notices starting within this many hours. Default 0."},
                "text": {"type": "string", "description": "Text the notice must contain, e.g. '01/19'"},
            },
        },
    },
    {
        "name": "get_notam",
        "description": "Get one NOTAM by id, e.g. 'DCA 01/045'. Works for expired notices too.",
        "input_schema": {
            "type": "object",
            "properties": {"id": {"type": "string"}},
            "required": ["id"],
        },
    },
    {
        "name": "propose_action",
        "description": "Queue a draft advisory or message for human approval. Nothing is sent.",
        "input_schema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["advisory_draft", "message_draft"]},
                "title": {"type": "string"},
                "body": {"type": "string"},
                "cites": {"type": "array", "items": {"type": "string"}, "description": "NOTAM ids the draft relies on"},
            },
            "required": ["kind", "title", "body", "cites"],
        },
    },
]


@dataclass
class Answer:
    text: str
    citations: list[str]
    grounded: bool
    problems: list[str]
    tool_calls: list[dict] = field(default_factory=list)
    proposals: list[int] = field(default_factory=list)


def _run_tool(name: str, args: dict, store: NotamStore, queue: ApprovalQueue,
              now: datetime, seen: set[str], proposals: list[int]) -> dict:
    if name == "search_notams":
        at = datetime.fromisoformat(args["at"]) if args.get("at") else now
        if at.tzinfo is None:
            at = at.replace(tzinfo=now.tzinfo)
        found = store.search(
            location=args.get("location"), keyword=args.get("keyword"), at=at,
            window_hours=float(args.get("window_hours") or 0), text=args.get("text"),
        )
        seen.update(n.id for n in found)
        return {"count": len(found), "notams": [describe(n, at) for n in found]}
    if name == "get_notam":
        n = store.get(args.get("id", ""))
        if n is None:
            return {"error": "no NOTAM with that id"}
        seen.add(n.id)
        return describe(n, now)
    if name == "propose_action":
        cites = [str(c) for c in args.get("cites", [])]
        missing = [c for c in cites if c not in seen]
        if missing or not cites:
            return {"error": "a proposal must cite NOTAMs you retrieved", "not_retrieved": missing}
        p = queue.propose(args["kind"], args["title"], args["body"], cites)
        proposals.append(p.id)
        return {"proposal_id": p.id, "status": "pending human approval"}
    return {"error": f"unknown tool {name}"}


def check(text: str, seen: set[str], store: NotamStore) -> tuple[list[str], list[str]]:
    """Return (citations in order of first use, problems)."""
    cited = list(dict.fromkeys(CITATION.findall(text)))
    problems = []
    for c in cited:
        if c not in store.ids():
            problems.append(f"cites {c}, which does not exist")
        elif c not in seen:
            problems.append(f"cites {c}, which was never retrieved")
    return cited, problems


def ask(question: str, store: NotamStore, queue: ApprovalQueue, client, now: datetime,
        model: str = DEFAULT_MODEL, max_turns: int = 8) -> Answer:
    """`client` is an anthropic.Anthropic() instance (or anything with messages.create)."""
    seen: set[str] = set()
    proposals: list[int] = []
    calls: list[dict] = []
    messages = [{"role": "user", "content": question}]
    text = ""
    for _ in range(max_turns):
        resp = client.messages.create(
            model=model, max_tokens=1024, system=SYSTEM.format(now=f"{now:%Y-%m-%d %H:%M}"),
            tools=TOOLS, messages=messages,
        )
        uses = [b for b in resp.content if b.type == "tool_use"]
        if not uses:
            text = "".join(b.text for b in resp.content if b.type == "text").strip()
            break
        results = []
        for use in uses:
            out = _run_tool(use.name, dict(use.input), store, queue, now, seen, proposals)
            calls.append({"tool": use.name, "input": dict(use.input)})
            results.append({"type": "tool_result", "tool_use_id": use.id, "content": json.dumps(out)})
        messages.append({"role": "assistant", "content": resp.content})
        messages.append({"role": "user", "content": results})
    else:
        return Answer("", [], False, ["no answer within the turn limit"], calls, proposals)

    cited, problems = check(text, seen, store)
    return Answer(text, cited, not problems, problems, calls, proposals)
