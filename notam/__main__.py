"""Command line: python -m notam <brief|decode|ask|eval> ..."""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

from .approvals import ApprovalQueue
from .parse import NotamError, parse
from .store import NotamStore, briefing, describe
from .synth import build


def _client():
    try:
        import anthropic
    except ImportError:
        sys.exit("Install the SDK first: pip install anthropic")
    return anthropic.Anthropic()        # reads ANTHROPIC_API_KEY


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="notam")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("brief", help="plain-language briefing for an airport (synthetic data)")
    b.add_argument("location")
    b.add_argument("--hours", type=float, default=24)
    d = sub.add_parser("decode", help="decode one NOTAM")
    d.add_argument("raw")
    a = sub.add_parser("ask", help="ask the assistant (needs ANTHROPIC_API_KEY)")
    a.add_argument("question")
    sub.add_parser("eval", help="run the evaluation set (needs ANTHROPIC_API_KEY)")
    args = ap.parse_args(argv)
    now = datetime.now(timezone.utc)

    if args.cmd == "decode":
        try:
            n = describe(parse(args.raw), now)
        except NotamError as e:
            print(f"Not a NOTAM this tool can read: {e}", file=sys.stderr)
            return 2
        print(f"{n['id']}  [{n['severity']}, {n['category']}, {n['status']}]\n{n['plain']}")
        return 0

    store = NotamStore.from_text(list(build(now).values()))
    if args.cmd == "brief":
        out = briefing(store, args.location, now, args.hours)
        c = out["counts"]
        print(f"{out['location']}: {c['active']} active, {c['upcoming']} starting within "
              f"{args.hours:g} h, {c['high']} high severity (synthetic data)\n")
        for i in out["items"]:
            print(f"[{i['severity']:<6}] {i['status']:<8} {i['id']}  {i['plain']}\n{'':18}{i['raw']}\n")
        return 0

    if args.cmd == "ask":
        from .assistant import ask
        queue = ApprovalQueue()
        ans = ask(args.question, store, queue, _client(), now)
        print(ans.text)
        if not ans.grounded:
            print("\nNOT GROUNDED: " + "; ".join(ans.problems))
        for p in queue.pending():
            print(f"\nWaiting for approval (#{p.id}, {p.kind}): {p.title}\n{p.body}")
        return 0 if ans.grounded else 1

    from .evalrun import run, write
    report = run(_client())
    write(report, Path(__file__).resolve().parent.parent)
    print(f"{report['passed']} of {report['total']} passed, {report['ungrounded']} ungrounded. "
          "See evals/RESULTS.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
