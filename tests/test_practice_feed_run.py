"""Following a request, and steps 8 to 10, for an app where one post reaches many feeds."""
import itertools
import json
import re

import pytest
from fastapi.testclient import TestClient

from app import practice_feed
from app.main import app
from app.practice_design import Counts
from app.practice_feed_run import FeedRun, RunSteps, approved, known, ours, review, run_lesson, view
from tests.test_practice_feed import METHODS, learner, position, situations

client = TestClient(app)
URL = "/api/practice/twitter"
DESIGNS = [None, Counts(lb=1, app=1, queue=1, worker=1, cache=1, db=1, shards=1), Counts(lb=2, app=3, queue=2, worker=2, cache=2, db=2, shards=5),
           Counts(lb=2, app=4, queue=2, worker=3, cache=6, db=3, shards=14), Counts(lb=1, app=40, queue=2, worker=900, cache=900, db=1, shards=300)]


@pytest.fixture(scope="module")
def built():
    return run_lesson("twitter")


@pytest.fixture
def preview(monkeypatch):
    monkeypatch.setenv("GUIDE_PREVIEW", "1")


def results(built):
    """Every method with many sizes, numbers and earlier choices."""
    feed = built.design
    split = next(q for q in [*feed.design.steps.questions, *feed.steps.questions] if q.id == "split")
    numbers = list(situations(feed))
    more = [{}, *({"split": i} for i in range(len(split.options))), {"availability": 2}, {"availability": 0, "consistency": 0},
            *({key: i} for key in ("confirm", "own_post", "large", "stored", "deletes", "photo") for i in range(3)), *({"database": i} for i in range(5))]
    for method, assumptions, design, extra in itertools.product(METHODS, numbers, DESIGNS, more):
        if extra and not {"split"} & set(extra) and assumptions not in (numbers[0], *numbers[-2:]):
            continue  # the rarer choices don't depend on the numbers in between
        if extra and design is DESIGNS[3]:
            continue
        for kept in ((0, 1, 2, 3), (0, 1, 2)) if not extra else ((0, 1, 2, 3),):
            for cached in (True, False) if design and method == "read" else (True,):
                counts = design if cached else design.model_copy(update={"cache": 0})
                values = learner(feed, method, assumptions, kept, **extra)
                yield method, extra, kept, values, known(built, values, counts, extra)


@pytest.fixture(scope="module")
def seen(built):
    """Worked out once, because there are thousands of them."""
    return [(method, extra, values, later, view(built, later)) for method, extra, _, values, later in results(built)]


def right(question):
    return [o for o in question["options"] if o["fit"] == "ours"]


def test_nothing_is_shown_before_approval(built, monkeypatch):
    monkeypatch.delenv("GUIDE_PREVIEW", raising=False)
    answer = client.post(f"{URL}/run", json={"assumptions": {}, "target": None, "kept": [0, 1, 2, 3]})
    assert answer.status_code == (200 if approved(built) else 404)
    assert client.get(f"{URL}/diagram").status_code == (200 if approved(built) else 404)


def test_the_review_page_is_up_to_date(built):
    assert (practice_feed.packs.CONTENT / "twitter" / "REVIEW-STEPS-8-10.md").read_text() == review(built)


def test_every_design_gets_one_right_answer_and_no_nonsense(seen):
    for method, extra, _, values, shown in seen:
        for q in shown["questions"]:
            good = len(right(q))
            assert good == 1 or q["id"] == "first_limit" and good, (method, extra, values["counts"], q["id"], good)
        text = json.dumps(shown)
        assert not re.search(r"\{\w+\}|undefined|None\b|\bnan\b|\binf\b", text.replace('"keep": null', "")), re.search(r".{60}(\{\w+\}|None\b|\bnan\b|\binf\b).{20}", text)
        assert not re.search(r"(?<![\d.,])1 (servers|shards|workers|posts|minutes|hours|spares)\b", text), re.search(r".{40}(?<![\d.,])1 (servers|shards|workers|posts|minutes|hours|spares)\b", text)


def test_no_step_talks_about_a_component_they_left_out(seen):
    for method, extra, _, values, shown in seen:
        c = values["counts"]
        mine = json.dumps([shown["walks"], shown["recap"], shown["diagram"]])
        if method == "read":
            assert not re.search(r"\b(queue|worker|(?<!have no )prepared feed)", mine, re.I), (extra, c)
        if not c.cache:
            assert not re.search(r"\bcached?\b", re.sub(r"Add a cache first|no prepared feeds and no cache", "", mine), re.I), (extra, c)
        if c.db == 1:
            assert not re.search(r"a standby has|The standby", mine), (extra, c)
        if c.shards == 1:
            assert "shard key" not in json.dumps([shown["walks"], shown["diagram"]]) or extra.get("split") is not None, (extra, c)


def test_every_request_uses_only_arrows_in_their_design(seen):
    arrows = {("users", "lb"), ("lb", "app"), ("app", "cache"), ("app", "db"), ("app", "queue"), ("queue", "worker"), ("worker", "cache"), ("worker", "db")}
    for method, extra, _, values, shown in seen:
        c, reached = values["counts"], set()
        here = {p for p in ("lb", "app", "queue", "worker", "cache", "db") if getattr(c, p)}
        mine = {(a, b) for a, b in arrows if a in here | {"users"} and b in here}
        for walk in shown["walks"]:
            been = ["users"]
            for hop in walk["hops"]:
                assert any((a, hop["at"]) in mine for a in been) and hop["at"] not in been, (method, extra, walk["id"], hop["at"])
                # Another component with an arrow from here could look right, so we must say why it isn't.
                other = {b for a, b in mine if a in been and b not in been and b != hop["at"]}
                assert other <= set(hop["not_yet"]), (method, walk["id"], hop["at"], other)
                been.append(hop["at"])
            reached |= set(been)
        assert reached == here | {"users"}, (method, c)


def test_the_bottleneck_agrees_with_the_design_test(built, seen):
    """Step 8 must never call a component overloaded that step 6 passed, or the other way round."""
    for method, extra, values, later, shown in seen:
        tested = practice_feed.test(built.design, values, later["counts"])
        over = any(c.kind == "breaks" and "bottleneck" in c.say for c in tested.checks)
        assert (min(later["limits"].values()) < 1) is over, (method, extra, later["counts"], later["limits"], [c.say for c in tested.checks])


def test_a_cache_failure_agrees_with_the_design_test(built, seen):
    for method, extra, values, later, shown in seen:
        if min(later["limits"].values()) < 1 or not later["counts"].cache:
            continue
        q = next(q for q in shown["questions"] if q["id"] == "cache_fails")
        fails = any("one cache server fails at peak" in c.say or "only one cache server" in c.say and "overloads" in c.say for c in practice_feed.test(built.design, values, later["counts"]).checks)
        assert right(q)[0]["text"].startswith("Feed loads start" if fails else "They keep"), (method, extra, later["counts"], [c.say for c in practice_feed.test(built.design, values, later["counts"]).checks])


def test_the_path_follows_the_fan_out_choice(built):
    at = lambda n, walk: [h["at"] for h in next(w for w in view(built, ours(built, {"fanout": n}))["walks"] if w["id"] == walk)["hops"]]
    assert at(0, "post") == ["lb", "app", "db", "cache"] and at(1, "post") == ["lb", "app", "db", "queue", "worker", "cache"]
    assert "queue" not in at(1, "delete") and at(0, "load") == at(1, "load") == ["lb", "app", "cache", "db"]


def test_growth_advice_follows_the_method_and_the_target(built):
    def best(method, counts=None, **choices):
        values = known(built, learner(built.design, method, **choices), counts, choices)
        return right(next(q for q in view(built, values)["questions"] if q["id"].startswith("grow")))[0]["text"]
    plain = Counts(lb=2, app=3, cache=0, db=2, shards=14)
    immediate = position(built.design, "fanout", "When a user opens")
    assert best("write") == "More cache servers" and best("read", plain) == "Add a cache" and best("read") == "Change to fan-out on write"
    goal = next(g for g in built.design.design.lesson.steps.goals if g.kind == "consistency")
    now = next(n for n, o in enumerate(goal.options) if practice_feed.known(built.design, {}, None, [0, 1, 2, 3], {"consistency": n})["immediate"])
    assert best("read", consistency=now) == "Split the reads better across shards" and immediate == 0
    few_workers = Counts(lb=2, app=3, queue=2, worker=1, cache=9, db=2, shards=5)
    assert best("write", few_workers) == "More workers"


def test_the_complete_diagram_matches_the_design(built, preview):
    shown = client.get(f"{URL}/diagram").json()
    parts = {p["id"]: p for p in shown["parts"]}
    assert set(parts) == {"users", "lb", "app", "queue", "worker", "cache", "db", "cdn", "files"} and parts["db"]["shards"] == 5
    assert all({a, b} <= set(parts) for a, b, *_ in shown["edges"]) and shown["users"]
    read = view(built, known(built, learner(built.design, "read"), None, {"cdn": 0, "files": 0}))["diagram"]
    assert {p["id"] for p in read["parts"]} == {"users", "lb", "app", "cache", "db"}


def test_bad_requests_are_refused(preview):
    good = {"assumptions": {}, "target": None, "kept": [0, 1, 2, 3], "choices": {"fanout": 1}}
    assert client.post(f"{URL}/run", json=good).status_code == 200
    assert client.post(f"{URL}/run", json=good | {"counts": {"lb": 1, "app": 1, "cache": 0, "db": 1, "shards": 1}}).status_code == 422
    assert client.post(f"{URL}/run", json=good | {"choices": {"confirm": 99, "deletes": -4}}).status_code == 200


def test_unclear_steps_are_refused(built):
    raw = built.steps.model_dump()
    raw["questions"][0]["options"][0]["fit"] = "ours"
    with pytest.raises(ValueError, match="exactly one option"):
        FeedRun(design=built.design, steps=RunSteps.model_validate(raw))
    raw = built.steps.model_dump()
    raw["walks"][0]["end"] = "It took {nonsense}."
    with pytest.raises(ValueError):
        FeedRun(design=built.design, steps=RunSteps.model_validate(raw))


def text_of(built, method, counts=None, **choices):
    values = known(built, learner(built.design, method, choices.pop("assumptions", None), **choices), counts, choices)
    return values, view(built, values)


def cassandra(built):
    q = next(q for q in built.design.steps.questions if q.id == "database")
    return next(i for i, o in enumerate(sorted(q.options, key=lambda o: o.text)) if "Cassandra" in o.text)


@pytest.mark.parametrize("method", METHODS)
def test_cassandra_is_never_given_a_primary_or_standby(built, method):
    for counts in (None, *DESIGNS[1:4]):
        values, shown = text_of(built, method, counts, database=cassandra(built))
        said = json.dumps([shown["walks"], shown["recap"], shown["diagram"], [q for q in shown["questions"] if q["id"] != "server_fails"]])
        assert not re.search(r"[Ss]tandby|[Ff]ail ?over|the primary", said), re.search(r".{80}([Ss]tandby|[Ff]ail ?over|the primary).{30}", said)
        assert values["counts"].db != 2, "Step 7 says to plan for three copies"
        fails = next(q for q in shown["questions"] if q["id"] == "server_fails")
        assert right(fails)[0]["text"].startswith("Almost nothing" if values["counts"].db > 1 else "Its posts wait")


def test_an_author_who_waits_is_never_told_they_dont(built):
    confirm = position(built.design, "confirm", "After it is in every")
    for own in range(3):
        shown = text_of(built, "both", confirm=confirm, own_post=own)[1]
        post = json.dumps([shown["walks"][0], shown["diagram"]])
        assert "doesn't wait" not in post and "sees it at once" not in post and "still waiting" in post


def test_the_first_fix_for_late_feeds_agrees_with_the_bottleneck(built, seen):
    for method, extra, _, later, shown in seen:
        late = next((q for q in shown["questions"] if q["id"] == "grow_feeds"), None)
        if late:
            full = {p: later["limits"][p] for p in ("worker", "cache", "db")}
            best, name = right(late)[0]["text"], {"worker": "More workers", "cache": "More cache servers", "db": "More database shards"}
            assert later[f"late_{next(p for p in name if name[p] == best)}"], (extra, full)


def test_a_bad_shard_key_gets_one_first_move(built):
    for i, shards in itertools.product(range(3), (1, 5)):
        values, shown = text_of(built, "read", Counts(lb=9, app=40, cache=9, db=2, shards=shards), split=i)
        best = right(next(q for q in shown["questions"] if q["id"] == "grow_reads"))[0]["effect"]
        bad = bool(values["time_key"] or values["post_key"])
        assert ("change the key to the author ID" in best) is bad and ("Change the shard key" in json.dumps(shown["recap"])) is bad


def test_small_numbers_are_not_rounded_up(built):
    said = json.dumps(text_of(built, "both", assumptions={"posts_per_day": 1000})[1])
    assert "less than a minute" in said and "73 GB" in said and "1 hour" not in said and "1 TB" not in said


def test_only_one_component_is_called_the_first_to_fix(built, seen):
    for *_, shown in seen:
        first = next(q for q in shown["questions"] if q["id"] == "first_limit")
        assert all(o["fit"] == "ours" for o in first["options"] if "add capacity here first" in o["effect"])


def test_the_delete_path_follows_the_method_they_chose(built):
    for start, queue in (("Remove it from every feed before", True), ("Remove it from every feed in", True), ("Mark it", False)):
        walk = next(w for w in text_of(built, "both", deletes=position(built.design, "deletes", start))[1]["walks"] if w["id"] == "delete")
        assert ("worker" in [h["at"] for h in walk["hops"]]) is queue
        assert "photo" in walk["end"]


def test_photos_follow_the_choice_in_step_six(built):
    edges = lambda start: {tuple(e[:2]) for e in text_of(built, "both", photo=position(built.design, "photo", start))[1]["diagram"]["edges"] if e[1] in ("files", "cdn")}
    assert edges("Through a CDN") == {("users", "cdn"), ("cdn", "files")} and edges("Directly") == {("users", "files")} and edges("Through the app") == {("app", "files")}


def test_workers_have_an_arrow_to_the_database(built):
    assert ["worker", "db"] in [e[:2] for e in text_of(built, "write")[1]["diagram"]["edges"]]


def test_close_means_close(seen):
    for *_, later, shown in seen:
        for o in next((q["options"] for q in shown["questions"] if q["id"] == "grow_feeds"), []):
            part = next(p for p, name in (("worker", "More workers"), ("cache", "More cache"), ("db", "More database")) if o["text"].startswith(name))
            assert o["fit"] != "fine" or later[f"near_{part}"]
    far = text_of(run_lesson("twitter"), "write", Counts(lb=9, app=99, queue=2, worker=1, cache=1, db=2, shards=5), assumptions={"posts_per_day": 5e7, "followers": 1000})[1]
    assert [o["fit"] for o in next(q for q in far["questions"] if q["id"] == "grow_feeds")["options"]].count("fine") <= 1


def test_what_a_failed_primary_stops_follows_the_shards(built):
    said = lambda shards, **c: json.dumps(next(q for q in text_of(built, "both", Counts(lb=2, app=3, queue=2, worker=2, cache=2, db=2, shards=shards), **c)[1]["questions"] if q["id"] == "db_fails"))
    assert "nobody can publish" in said(1) and "nobody can publish" not in said(5) and "other shards still work" in said(5)


def test_a_brief_overload_is_not_called_wrong(built):
    q = next(q for q in text_of(built, "read")[1]["questions"] if q["id"] == "cache_fails")
    assert [o["fit"] for o in q["options"]] == ["ours", "fine", "poor"]


def test_short_lived_copies_still_check_for_deleted_posts(built):
    q = next(q for q in text_of(built, "both")[1]["questions"] if q["id"] == "hot_posts")
    assert "still checks the status" in right(q)[0]["effect"]
