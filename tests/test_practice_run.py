"""Steps 8 to 10: failures, growth, running it and security, all about the design the learner drew."""
import json

import pytest
from fastapi.testclient import TestClient

from app import packs, practice, practice_design, practice_feed_run
from app import practice_run as steps
from app.main import app
from app.practice_design import Counts, sizing
from app.practice_run import RunLesson, RunSteps, known, recap, view

client = TestClient(app)
URL = "/api/practice/url-shortener/run"
OURS = Counts(lb=2, app=3, cache=0, db=2, shards=1)


@pytest.fixture
def built():
    return steps.run_lesson("url-shortener")


def about(built, counts=None, assumptions=None, target=None, kept=(0, 1, 2), choices=None):
    values = practice_design.known(built.design, assumptions or {}, target, list(kept))
    return known(built, values, counts, choices or {})


def right(shown, key):
    return [o["text"] for q in shown["questions"] if q["id"] == key for o in q["options"] if o["fit"] == "ours"]


def test_nothing_is_shown_before_approval(monkeypatch):
    monkeypatch.delenv("GUIDE_PREVIEW", raising=False)
    for earlier in (practice, practice_design):
        monkeypatch.setattr(earlier, "approved", lambda built: True)
    monkeypatch.setattr(steps, "approved", lambda built: False)
    assert client.get("/api/practice/url-shortener").json()["run"] is False
    assert client.post(URL, json={"assumptions": {}, "kept": [0, 1, 2]}).status_code == 404


def test_the_review_page_is_up_to_date(built):
    assert (packs.CONTENT / "url-shortener" / "REVIEW-STEPS-8-10.md").read_text() == steps.review(built)


def test_our_recap_agrees_with_the_pack(built):
    rows = dict(recap(about(built, OURS)))
    assert "7 servers" in rows["What you built"] and "7 servers" in built.design.lesson.pack.designs.running.cost
    assert "database, overloaded above about 1.4 times" in rows["The bottleneck"] and "5.5 years" in rows["When storage runs out"]
    assert "cache" in rows["What to do next as it grows"]


@pytest.mark.parametrize("counts, part", [(OURS, "The database"), (Counts(lb=2, app=2, cache=0, db=2, shards=1), "The app servers"),
                                          (Counts(lb=2, app=20, cache=2, db=2, shards=1), "The database"), (Counts(lb=2, app=9, cache=0, db=2, shards=9), "The app servers")])
def test_the_first_part_to_fill_up_is_worked_out(built, counts, part):
    """Checked against the simulator: just below the limit it holds, just above it doesn't."""
    values = about(built, counts)
    assert right(view(built, values), "first_limit") == [part]
    room = min(values["limits"].values())
    graph = practice_design._graph(counts)
    for traffic, holds in ((room * 0.99, True), (room * 1.1, False)):
        assert (packs.run(built.design.lesson.pack, graph, traffic).success_rate >= 0.99) is holds


def test_the_standby_question_follows_their_design(built):
    saved = next(q for q in built.design.steps.questions if q.id == "saved")
    main_only = next(i for i, o in enumerate(saved.options) if o.text == "After the primary has it")
    assert right(view(built, about(built, OURS)), "standby_dies") == ["Creating URLs"]
    assert right(view(built, about(built, OURS.model_copy(update={"db": 3}))), "standby_dies") == ["Nothing"]
    assert right(view(built, about(built, OURS, choices={"saved": main_only})), "standby_dies") == ["Nothing"]


def test_growth_and_region_advice_follow_their_numbers(built):
    assert right(view(built, about(built)), "growth_fix") == ["A cache"]
    assert right(view(built, about(built, OURS.model_copy(update={"cache": 2}))), "growth_fix") == ["Shards"]
    assert right(view(built, about(built, assumptions={"opens_per_link": 1})), "growth_fix") == ["Shards"]
    assert right(view(built, about(built)), "region") == ["Accept the risk, and say so"]
    strict = view(built, about(built, target=0.9999))
    assert right(strict, "region") == ["Run in a second region too"] and "4.3" in json.dumps(strict)


def test_turning_links_off_is_only_asked_about_if_they_have_it(built):
    without = view(built, about(built, kept=(0, 1)))
    assert not right(without, "who_off") and "You left out disabling URLs" in json.dumps(without)


def test_every_allowed_design_gets_one_right_answer_and_no_nonsense(built):
    for edge in ("low", "high"):
        assumptions = {i.id: getattr(i, edge) for i in built.design.lesson.steps.inputs}
        for target in (0.99, 0.999, 0.9999):
            for with_cache in (False, True):
                rows = sizing(built.design, practice_design.known(built.design, assumptions, target, [0, 1]), with_cache)
                counts = Counts(**{"cache": 0} | {r["part"]: r["copies"] for r in rows}, shards=rows[-1]["shards"])
                shown = view(built, about(built, counts, assumptions, target, (0, 1)))
                assert "already overloaded" not in json.dumps(shown) and "about 1 times" not in json.dumps(shown)
                for q in shown["questions"]:
                    assert [o["fit"] for o in q["options"]].count("ours") >= 1 and (q["id"] == "first_limit" or len(q["options"]) == 3)


def test_a_design_that_no_longer_fits_is_told_so(built):
    rows = dict(recap(about(built, OURS, {"links_per_day": 1e8})))
    assert "already overloaded" in rows["The bottleneck"]


def test_bad_requests_are_refused(monkeypatch):
    monkeypatch.setenv("GUIDE_PREVIEW", "1")
    good = {"assumptions": {}, "kept": [0, 1, 2], "counts": OURS.model_dump(), "choices": {"saved": 99}}
    assert client.post(URL, json=good).status_code == 200
    for change in ({"target": 0.5}, {"counts": OURS.model_dump() | {"db": 0}}, {"choices": {"saved": "x"}}):
        assert client.post(URL, json=good | change).status_code == 422


def test_unclear_steps_are_refused(built):
    raw = built.steps.model_dump(mode="json")

    def broken(change, reason):
        copy = json.loads(json.dumps(raw))
        change(copy)
        with pytest.raises(ValueError, match=reason):
            RunLesson(design=built.design, steps=RunSteps.model_validate(copy))
    broken(lambda s: s["questions"][0]["options"][0].update(fit="ours"), "exactly one")
    broken(lambda s: s["questions"][0]["options"][0].update(keep="Kept"), "only a decision")
    broken(lambda s: s["watch"][0].update(note="{nothing}"), "never worked out")


def test_the_complete_diagram_matches_the_design(built):
    ours = steps.diagram(about(built, OURS))
    assert {p["id"]: p["copies"] for p in ours["parts"]} == {"users": 1, "lb": 2, "app": 3, "db": 2}
    assert ours["edges"] == [["users", "lb", "3,500"], ["lb", "app", "3,500"], ["app", "db", "3,500"]]
    big = steps.diagram(about(built, Counts(lb=2, app=60, cache=2, db=3, shards=10)))
    names = {p["id"] for p in big["parts"]}
    assert "cache" in names and all(a in names and b in names for a, b, _ in big["edges"]) and all(h["under"] in names for h in big["helpers"])
    assert next(p for p in big["parts"] if p["id"] == "db")["shards"] == 10 and ["app", "cache", "3,500"] in big["edges"]


def test_the_complete_diagram_is_hidden_until_approved(monkeypatch):
    monkeypatch.delenv("GUIDE_PREVIEW", raising=False)
    for earlier in (practice, practice_design):
        monkeypatch.setattr(earlier, "approved", lambda built: True)
    monkeypatch.setattr(practice_feed_run, "approved", lambda built: False)
    assert client.get("/api/practice/twitter/diagram").status_code == 404
    monkeypatch.setattr(practice_feed_run, "approved", lambda built: True)
    assert client.get("/api/practice/twitter/diagram").json()["parts"]
    monkeypatch.setattr(steps, "approved", lambda built: False)
    assert client.get("/api/practice/url-shortener/diagram").status_code == 404
    monkeypatch.setattr(steps, "approved", lambda built: True)
    assert client.get("/api/practice/url-shortener/diagram").json()["parts"][-1]["name"] == "Database"


def said(shown, key):
    return {o["text"]: o["effect"] for q in shown["questions"] if q["id"] == key for o in q["options"]}


@pytest.mark.parametrize("saved, waits", [(0, False), (1, False), (2, True)])
def test_what_a_failure_loses_follows_when_they_confirm(built, saved, waits):
    """Confirming early can lose the newest URLs. The same screen must never also say that nothing is lost."""
    shown = view(built, about(built, OURS, choices={"saved": saved}))
    failure = said(shown, "main_dies")
    assert ("newest URLs may be lost" in failure["Requests fail for a minute or two"]) is not waits
    assert not any(word in json.dumps(shown) for word in ("Some saved URLs", "You chose asynchronous"))
    assert ("before the standby has it" in json.dumps(shown["diagram"])) is not waits
    assert ("has to wait too" in said(shown, "standby_dies")["Creating URLs"]) is waits


def test_the_recap_follows_where_they_read_from(built):
    ours, theirs = (dict(recap(about(built, OURS, choices=c)))["The trade-offs"] for c in ({"reads": 1}, {"reads": 0}))
    assert "serves no traffic" in ours and "read from any replica" in theirs and "serves no traffic" not in theirs


def test_recovery_stops_before_the_mistake(built):
    assert "up to just before the delete" in said(view(built, about(built)), "mistake")["Restore from a backup"]


def test_a_design_without_a_standby_is_never_told_it_has_one(built):
    shown = view(built, about(built, OURS.model_copy(update={"db": 1})))
    failure = next(q for q in shown["questions"] if q["id"] == "main_dies")
    assert [o["fit"] for o in failure["options"]] == ["poor", "poor", "ours"]
    assert "standby_dies" not in {q["id"] for q in shown["questions"]} and "no standby" in dict(shown["recap"])["The trade-offs"]
    three = dict(recap(about(built, OURS.model_copy(update={"db": 1, "shards": 3}))))
    assert "no standby" in three["The trade-offs"] and "1 server in each" in three["What you built"]


def test_later_steps_never_contradict_the_design_test(built):
    """Slightly over a limit passes the design test, so nothing later may call it overloaded."""
    shown = view(built, about(built, OURS.model_copy(update={"app": 2}), assumptions={"busy_factor": 3.5}))
    assert "overloaded at your peak" not in json.dumps(shown) and "0.9" not in dict(shown["recap"])["The bottleneck"]
    assert "no spare app server" in said(shown, "release")["In a rolling deployment"]


def test_stale_data_is_a_trade_off_only_when_a_record_can_change(built):
    for kept, changes in (((0, 1), False), ((0, 1, 2), True)):
        for read in (0, 2):
            text = dict(recap(about(built, OURS, kept=kept, choices={"reads": read})))["The trade-offs"]
            assert ("out of date" in text) is changes and ("may not be found" in text) is (read == 0)
        assert ("stale" in said(view(built, about(built, OURS, kept=kept)), "growth_fix")["A cache"]) is changes
