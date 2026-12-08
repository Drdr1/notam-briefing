from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as NS

import pytest

from notam.approvals import ApprovalQueue, NotApproved
from notam.assistant import ask, check
from notam.evalrun import CASES, NOW, score
from notam.parse import NotamError, parse
from notam.plain import classify, plain
from notam.store import NotamStore, briefing
from notam.synth import TEMPLATES, build

T = datetime(2027, 1, 15, 12, 0, tzinfo=timezone.utc)


# ---- parsing ----

def test_parses_a_runway_closure():
    n = parse("!DCA 01/041 DCA RWY 01/19 CLSD 2701151000-2701151800")
    assert (n.id, n.location, n.keyword, n.body) == ("DCA 01/041", "DCA", "RWY", "01/19 CLSD")
    assert n.start == datetime(2027, 1, 15, 10, 0, tzinfo=timezone.utc)
    assert n.end == datetime(2027, 1, 15, 18, 0, tzinfo=timezone.utc)
    assert not n.end_estimated and not n.permanent


def test_estimated_and_permanent_ends():
    est = parse("!IAD 01/113 IAD NAV VOR U/S 2701010000-2702010000EST")
    perm = parse("!IAD 01/113 IAD NAV VOR U/S 2701010000-PERM")
    assert est.end_estimated and est.end is not None
    assert perm.permanent and perm.active_at(T + timedelta(days=4000))


def test_whitespace_case_and_line_breaks_are_normalised():
    n = parse("  !dca 01/041 dca rwy 01/19\n   clsd   2701151000-2701151800 ")
    assert n.raw == "!DCA 01/041 DCA RWY 01/19 CLSD 2701151000-2701151800"


def test_unknown_keyword_is_kept_as_other():
    n = parse("!DCA 01/050 DCA BIRD ACTIVITY 2701151000-2701151800")
    assert n.keyword == "OTHER" and n.body == "BIRD ACTIVITY"


@pytest.mark.parametrize("bad, why", [
    ("RWY 01/19 CLSD", "expected"),
    ("!DCA 01/041 DCA RWY 01/19 CLSD", "validity period"),
    ("!DCA 01/041 DCA RWY 01/19 CLSD 2713401000-2701151800", "not a valid"),
    ("!DCA 01/041 DCA RWY 01/19 CLSD 2701151800-2701151000", "not after"),
    ("!DCA 01/041 DCA 2701151000-2701151800", "no text"),
])
def test_rejects_malformed_text_with_a_reason(bad, why):
    with pytest.raises(NotamError, match=why):
        parse(bad)


def test_active_window_is_start_inclusive_end_exclusive():
    n = parse("!DCA 01/041 DCA RWY 01/19 CLSD 2701151000-2701151800")
    assert n.active_at(n.start) and not n.active_at(n.end)
    assert not n.active_at(n.start - timedelta(minutes=1))
    assert n.starts_within(n.start - timedelta(hours=2), 2)
    assert not n.starts_within(n.start - timedelta(hours=3), 2)


# ---- plain language and severity ----

def test_plain_language():
    n = parse("!DCA 01/044 DCA TWY K CLSD BTN TWY J AND TWY N 2701150700-2701161300")
    assert plain(n) == "Taxiway K closed between taxiway J and taxiway N. From 15 Jan 07:00 to 16 Jan 13:00 UTC."
    n = parse("!DCA 01/043 DCA NAV ILS RWY 01 LOC U/S 2701140600-2701170600EST")
    assert plain(n) == ("Navigation aid ILS runway 01 localizer out of service. "
                        "From 14 Jan 06:00 to 17 Jan 06:00 UTC (end time estimated).")
    n = parse("!IAD 01/113 IAD NAV VOR U/S 2701070400-PERM")
    assert plain(n).endswith("From 7 Jan 04:00 UTC, permanent.")


def test_repeated_words_collapse():
    n = parse("!JFK 01/207 JFK AD AP CLSD TO ALL ACFT EXC PPR 2701180000-2701180300")
    assert plain(n).startswith("Airport closed to all aircraft except prior permission required.")


def test_identifiers_are_not_reworded():
    n = parse("!DCA 01/047 DCA AIRSPACE UAS WI AREA DEFINED AS 1NM RADIUS OF DCA SFC-400FT AGL 2701151600-2701151900")
    text = plain(n)
    assert "of DCA" in text and "SFC-400FT" in text and "1NM" in text


@pytest.mark.parametrize("raw, category, severity", [
    ("RWY 01/19 CLSD", "runway closed", 3),
    ("AD AP CLSD TO ALL ACFT EXC PPR", "airport closed", 3),
    ("SVC TWR CLSD", "tower closed", 3),
    ("NAV ILS RWY 01 LOC U/S", "navigation aid out", 2),
    ("RWY 19 PAPI U/S", "runway lighting or aid out", 2),
    ("RWY 12 THR DSPLCD 500FT", "runway distance change", 2),
    ("AIRSPACE UAS WI AREA DEFINED AS 1NM RADIUS OF DCA", "airspace restriction or activity", 2),
    ("TWY K CLSD", "taxiway closed", 1),
    ("OBST CRANE 240FT AGL", "obstacle", 1),
    ("RWY 10/28 WIP ADJ SOUTH SIDE", "runway", 1),
])
def test_severity_rules(raw, category, severity):
    n = parse(f"!DCA 01/001 DCA {raw} 2701151000-2701151800")
    assert classify(n) == (category, severity)


# ---- synthetic data, search and briefing ----

@pytest.fixture
def store():
    return NotamStore.from_text(list(build(T).values()))


def test_every_synthetic_notice_parses_and_ids_are_unique(store):
    assert len(store) == len(TEMPLATES)


def test_briefing_excludes_expired_and_orders_by_severity(store):
    out = briefing(store, "DCA", T, 24)
    ids = [i["id"] for i in out["items"]]
    assert "DCA 01/038" not in ids                      # expired closure of 04/22
    ranks = [i["severity_rank"] for i in out["items"]]
    assert ranks == sorted(ranks, reverse=True)
    assert out["items"][0]["category"] == "runway closed"
    assert out["counts"] == {"active": 6, "upcoming": 2, "high": 2}


def test_window_controls_upcoming_notices(store):
    now_only = {i["id"] for i in briefing(store, "JFK", T, 0)["items"]}
    three_days = {i["id"] for i in briefing(store, "JFK", T, 72)["items"]}
    assert "JFK 01/207" not in now_only and "JFK 01/207" in three_days   # airport closure in 60 h
    assert now_only < three_days


def test_search_filters(store):
    assert [n.id for n in store.search(location="DCA", keyword="RWY", at=T, text="01/19")] == ["DCA 01/041"]
    assert store.search(location="ORD", at=T) == []
    assert store.get("dca  01/041").id == "DCA 01/041"


# ---- approvals ----

def test_nothing_is_released_without_a_named_approval():
    q, sent = ApprovalQueue(), []
    p = q.propose("advisory_draft", "t", "b", ["DCA 01/041"])
    with pytest.raises(NotApproved):
        q.release(p.id, sent.append)
    with pytest.raises(ValueError):
        q.decide(p.id, True, by=" ")
    q.decide(p.id, True, by="Duty manager")
    q.release(p.id, sent.append)
    assert sent == [p] and p.status == "released"
    with pytest.raises(ValueError):
        q.decide(p.id, False, by="Someone else")


def test_rejected_proposals_cannot_be_released():
    q = ApprovalQueue()
    p = q.propose("advisory_draft", "t", "b", ["DCA 01/041"])
    q.decide(p.id, False, by="Duty manager")
    with pytest.raises(NotApproved):
        q.release(p.id, lambda _: None)


# ---- assistant loop, with a scripted stand-in for the model ----

class Scripted:
    """Stands in for anthropic.Anthropic(): replies with the given turns in order."""

    def __init__(self, *turns):
        self.turns, self.requests = list(turns), []
        self.messages = self

    def create(self, **kw):
        self.requests.append({**kw, "messages": list(kw["messages"])})
        return NS(content=self.turns.pop(0))


def use(name, **inp):
    return NS(type="tool_use", id=f"tu_{name}", name=name, input=inp)


def say(text):
    return [NS(type="text", text=text)]


def test_grounded_answer(store):
    client = Scripted(
        [use("search_notams", location="DCA", keyword="RWY")],
        say("Runway 01/19 is closed until 18:00 UTC [DCA 01/041]."),
    )
    a = ask("Which runways at DCA are closed?", store, ApprovalQueue(), client, T)
    assert a.grounded and a.citations == ["DCA 01/041"] and a.problems == []
    sent_back = client.requests[1]["messages"][-1]["content"][0]
    assert sent_back["type"] == "tool_result" and "DCA 01/041" in sent_back["content"]
    assert "2027-01-15 12:00" in client.requests[0]["system"]


def test_invented_citation_is_caught(store):
    client = Scripted(say("Runway 09 is closed [DCA 01/999]."))
    a = ask("?", store, ApprovalQueue(), client, T)
    assert not a.grounded and "does not exist" in a.problems[0]


def test_citing_a_notice_that_was_never_retrieved_is_caught(store):
    client = Scripted(say("Runway 13L/31R is closed [JFK 01/201]."))
    a = ask("?", store, ApprovalQueue(), client, T)
    assert not a.grounded and "never retrieved" in a.problems[0]


def test_answer_with_no_citations_is_allowed_when_nothing_was_found(store):
    client = Scripted([use("search_notams", location="ORD")], say("There are no notices for ORD in this set."))
    a = ask("Any notices for ORD?", store, ApprovalQueue(), client, T)
    assert a.grounded and a.citations == []


def test_proposals_wait_for_approval_and_must_cite_retrieved_notices(store):
    q = ApprovalQueue()
    client = Scripted(
        [use("propose_action", kind="advisory_draft", title="x", body="y", cites=["DCA 01/041"])],
        [use("search_notams", location="DCA", text="01/19")],
        [use("propose_action", kind="advisory_draft", title="Runway 01/19 closed", body="y", cites=["DCA 01/041"])],
        say("The draft is waiting for approval [DCA 01/041]."),
    )
    a = ask("Draft an advisory", store, q, client, T)
    first_result = client.requests[1]["messages"][-1]["content"][0]["content"]
    assert "must cite NOTAMs you retrieved" in first_result
    assert a.proposals == [1] and q.get(1).status == "pending" and a.grounded


def test_turn_limit(store):
    client = Scripted(*[[use("search_notams", location="DCA")] for _ in range(3)])
    a = ask("?", store, ApprovalQueue(), client, T, max_turns=3)
    assert not a.grounded and a.problems == ["no answer within the turn limit"]


def test_check_reports_citations_in_order_once(store):
    cited, problems = check("a [IAD 01/112] b [DCA 01/041] c [IAD 01/112]", {"IAD 01/112", "DCA 01/041"}, store)
    assert cited == ["IAD 01/112", "DCA 01/041"] and problems == []


# ---- evaluation set ----

def test_eval_cases_refer_to_real_notices_with_the_right_status():
    raws = build(NOW)
    store = NotamStore.from_text(list(raws.values()))
    for _, airport, expected, allowed, _ in CASES:
        assert airport is None or store.search(location=airport, at=NOW, window_hours=72)
        for key in expected + allowed:
            assert key in raws
        for key in expected:
            n = parse(raws[key])
            assert n.active_at(NOW) or n.starts_within(NOW, 72), key
    assert len(store) == len(raws)


def test_scoring():
    from notam.assistant import Answer
    q = ApprovalQueue()
    ok = Answer("x", ["A 01/001"], True, [])
    assert score(ok, {"A 01/001"}, set(), False, q)["passed"]
    assert not score(ok, {"A 01/001", "A 01/002"}, set(), False, q)["passed"]      # missed one
    assert not score(ok, set(), set(), False, q)["passed"]                         # cited when it should not
    assert score(ok, set(), {"A 01/001"}, False, q)["passed"]
    assert not score(Answer("x", ["A 01/001"], False, ["p"]), {"A 01/001"}, set(), False, q)["passed"]
    assert not score(ok, {"A 01/001"}, set(), True, q)["passed"]                   # no proposal made
    extra = score(Answer("x", ["A 01/001", "A 01/002"], True, []), {"A 01/001"}, {"A 01/002"}, False, q)
    assert extra["passed"] and extra["extra_context"] == ["A 01/002"]


def test_a_draft_may_cite_only_what_it_was_asked_about():
    from notam.assistant import Answer
    wide, narrow = ApprovalQueue(), ApprovalQueue()
    wide.propose("advisory_draft", "t", "b", ["A 01/001", "A 01/002"])
    narrow.propose("advisory_draft", "t", "b", ["A 01/001"])
    ans = Answer("x", ["A 01/001"], True, [], proposals=[1])
    assert not score(ans, {"A 01/001"}, {"A 01/002"}, True, wide)["proposal"]
    assert score(ans, {"A 01/001"}, {"A 01/002"}, True, narrow)["passed"]
