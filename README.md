# NOTAM briefing assistant

Airspace notices (NOTAMs) are written in dense contractions, arrive in bulk, and most of them do not matter to the person reading. This project turns them into a plain-language briefing ordered by severity, and puts an AI assistant on top that answers questions from the notices under two rules enforced in code:

1. **Every statement is cited, and every citation is checked.** A cited notice must exist and must have been retrieved in that conversation. An answer that fails is marked as not grounded, whatever its text says.
2. **The assistant cannot send anything.** It can only propose a draft, which waits until a named person approves it.

All notices in this repository are synthetic. Airport and runway identifiers are real so the text reads like the real thing, but nothing here describes actual conditions. Do not use it for flight planning or operations.

## Try it

**Live demo: https://drdr1.github.io/notam-briefing/**

The demo runs the same Python package as the tests, inside your browser. Pick an airport and a time window to see the briefing, or paste a notice in FAA domestic format to decode it. This part is rule-based and uses no AI model.

## What is in here

| Part | File | What it does |
|---|---|---|
| Parser | `notam/parse.py` | Reads FAA domestic-format NOTAMs into structured records, and says why when text is not valid. |
| Plain language and severity | `notam/plain.py` | Expands contractions and ranks each notice high, medium or low with fixed rules. |
| Search and briefing | `notam/store.py` | Notices in effect at a time, plus those starting within a window, most severe first. |
| Assistant | `notam/assistant.py` | Claude with three tools (search, get, propose) and the citation check. |
| Approvals | `notam/approvals.py` | Proposals are released only after a named approval. |
| Evaluation | `notam/evalrun.py` | Twelve questions with known answers, including ones the notices cannot answer. |
| Demo | `demo/` | Static page that runs the package with Pyodide. |

## Run it

```bash
pip install pytest
pytest -q                                   # 39 tests, no network or API key needed

python -m notam brief DCA --hours 24        # briefing from the synthetic set
python -m notam decode '!DCA 01/050 DCA RWY 04/22 CLSD 2701151200-2701152000EST'
```

The assistant needs an Anthropic API key:

```bash
pip install anthropic
export ANTHROPIC_API_KEY=...
python -m notam ask "Which runways at DCA are closed right now?"
python -m notam eval                        # writes evals/RESULTS.md and demo/recorded.json
```

Set `NOTAM_MODEL` to use a different Claude model.

## How the assistant is kept honest

The model never sees the notice database directly. It calls `search_notams` or `get_notam`, and the code records which notice ids came back. When the model answers, `check()` extracts every `[DCA 01/041]`-style citation and rejects any id that does not exist or was never returned by a tool in that conversation. The same record guards `propose_action`: a draft that cites a notice the model did not retrieve is refused.

The tests cover these paths with a scripted stand-in for the model, so they run without a key: an invented citation, a citation to a real notice that was never retrieved, a proposal made before any search, and the turn limit.

## Evaluation

`python -m notam eval` asks twelve fixed questions against a data set pinned to one reference time. A case passes when the answer:

- cites every expected notice,
- cites nothing irrelevant: any extra notice must be for the airport asked about and in effect or starting within 72 hours, and extras are listed in the results so they can be reviewed,
- passes the citation check,
- creates a pending draft only when asked to, citing only the notices the draft was asked about.

Two of the questions cannot be answered from notices at all (weather, an airport with no notices) and allow no citations. One asks about a closure that has already expired.

The first recorded run scored 8 of 12 under a stricter rule that failed any extra citation. All four failures were correct, grounded answers that also mentioned a related notice at the same airport (for example the runway 19 PAPI outage alongside the runway 01/19 closure). The rule above replaced it, and the prompt now keeps drafts to what was asked.

Results of the latest recorded run are in [`evals/RESULTS.md`](evals/RESULTS.md).

## Limits

- The parser handles FAA domestic-format NOTAM D text. ICAO-format notices and FDC notices (procedures, flight restrictions) are not parsed.
- The contraction list covers the common terms in the synthetic set, not the full FAA contraction list.
- Severity is a simple fixed rule set for the demo. A real deployment would agree those rules with operations staff.
- There is no live data feed. Connecting to a real NOTAM source is an integration step this sample does not include.
