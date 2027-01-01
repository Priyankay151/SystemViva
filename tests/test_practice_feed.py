"""Steps 6 and 7 for an app where one post reaches many feeds."""
import itertools
import json
import re

import pytest
from fastapi.testclient import TestClient

from app import packs, practice
from app.graph import Edge, Graph, Node
from app.main import app
from app.practice_design import Counts
from app.practice_feed import FeedLesson, FeedSteps, approved, feed_lesson, known, review, scenarios, sizing, view
from app.practice_feed import test as check  # not a test by itself
from app.problems import PROBLEMS
from app.simulate import simulate

client = TestClient(app)
URL = "/api/practice/twitter"
METHODS = ("read", "write", "both")


@pytest.fixture
def feed():
    return feed_lesson("twitter")


@pytest.fixture
def preview(monkeypatch):
    monkeypatch.setenv("GUIDE_PREVIEW", "1")


def position(feed, question, start):
    questions = [*feed.design.steps.questions, *feed.steps.questions]
    return next(n for n, o in enumerate(next(q for q in questions if q.id == question).options) if o.text.startswith(start))


def learner(feed, method=None, assumptions=None, kept=(0, 1, 2, 3), **choices):
    if method:
        choices["fanout"] = next(n for n, o in enumerate(next(q for q in feed.steps.questions if q.first).options) if o.method == method)
    return known(feed, assumptions or {}, None, list(kept), choices)


def counts(rows):
    return Counts(**{"cache": 0} | {r["part"]: r["copies"] for r in rows}, shards=rows[-1]["shards"])


def situations(feed):
    """Our numbers, each input at its ends and slightly higher, then all of them together."""
    lesson = feed.design.lesson
    usual = practice.values_for(lesson, {})
    inputs = {i.id: (i.low, i.high, min(i.high, usual[i.id] * 1.1), min(i.high, usual[i.id] * 1.6)) for i in lesson.steps.inputs}
    yield {}
    yield from ({name: value} for name, values in inputs.items() for value in values)
    yield from ({name: values[k] for name, values in inputs.items()} for k in (0, 1))


def every(feed):
    for assumptions, method, availability in itertools.product(situations(feed), METHODS, (0, 1, 2)):
        yield assumptions, method, learner(feed, method, assumptions, availability=availability)


def test_nothing_is_shown_before_approval(feed, monkeypatch):
    monkeypatch.delenv("GUIDE_PREVIEW", raising=False)
    shown = client.post(f"{URL}/design", json={"assumptions": {}, "target": None, "kept": [0, 1, 2, 3]}).json()
    assert shown["ready"] == (7 if approved(feed) else 5) and bool(shown["parts"]) is approved(feed)


def test_the_fan_out_choice_comes_first_and_shapes_the_rest(feed, preview):
    ask = lambda n: client.post(f"{URL}/design", json={"assumptions": {}, "target": None, "kept": [0, 1, 2, 3], "choices": {"fanout": n}}).json()
    first = next(q for q in ask(0)["questions"] if q.get("first"))
    assert first["id"] == ask(0)["restart"] and "69,000" in first["given"] and "5,000" in first["given"]
    read, write, both = (ask(n) for n in range(3))
    core = lambda shown: {p["text"] for p in shown["parts"] if p["kind"] == "core"}
    assert core(write) == core(both) == core(read) | {"Cache", "Message queue", "Worker"}
    assert "queue" not in read["limits"] and "queue" in write["limits"] and read["unused"] and not write["unused"]
    asked = lambda shown: {q["id"] for q in shown["questions"]}
    assert {"large"} == asked(write) - asked(both) and {"cutoff"} == asked(both) - asked(write) and "popular" in asked(read)
    assert not {"stored", "inactive", "deletes", "own_post"} & asked(read)
    assert {q["section"] for q in both["questions"]} == {"Data model", "API calls", "High-level design", "Choices"}


def test_our_sizes_match_interview_mode(feed):
    rows = {r["part"]: (r["copies"], r["shards"]) for r in sizing(learner(feed), True)}
    assert rows == {"lb": (2, 1), "app": (3, 1), "queue": (2, 1), "worker": (2, 1), "cache": (2, 1), "db": (2, 5)}


def test_our_sizes_pass_for_every_allowed_number(feed):
    for assumptions, method, values in every(feed):
        for cached in (True, False):
            result = check(feed, values, counts(sizing(values, cached)))
            assert result.passed, (assumptions, method, cached, [c.say for c in result.checks if c.kind == "breaks"])
            assert not any("gives you that headroom" in c.say for c in result.checks), (assumptions, method, cached)


def test_each_question_has_one_answer_of_ours(feed):
    for assumptions, method, values in every(feed):
        for q in view(feed, values)["questions"]:
            assert [o["fit"] for o in q["options"]].count("ours") == 1, (assumptions, method, q["id"])


def test_the_best_method_follows_the_numbers(feed):
    def ours(**assumptions):
        q = next(q for q in view(feed, learner(feed, assumptions=assumptions))["questions"] if q.get("first"))
        return next(o["keep"] for o in q["options"] if o["fit"] == "ours")
    assert "except" in ours() and "except" in ours(posts_per_day=5_500_000)
    assert ours(posts_per_day=100_000) == "Fan-out on read"  # a small app can build each feed
    assert "except" in ours(followers=10_000) and "except" in ours(years_kept=50)  # neither changes how reads compare with writes


def test_the_freshness_target_reaches_the_first_decision(feed):
    now = next(n for n, o in enumerate(next(g for g in feed.design.lesson.steps.goals if g.kind == "consistency").options) if o.text == "Immediately")
    q = next(q for q in view(feed, learner(feed, consistency=now))["questions"] if q.get("first"))
    assert [o["fit"] for o in q["options"]] == ["ours", "possible", "possible"] and "see a new post immediately" in q["given"]
    assert all("change that target" in o["effect"] for o in q["options"][1:])


def test_a_later_choice_reaches_the_text_that_depends_on_it(feed):
    effect = lambda question, **how: next(o["effect"] for q in view(feed, learner(feed, **how))["questions"] if q["id"] == question for o in q["options"] if o["fit"] == "ours")
    assert "store only IDs, each" in effect("deletes", method="both") and "full copies of the post" in effect("deletes", method="both", stored=position(feed, "stored", "A full"))
    assert "needs the author ID" in effect("database", method="both", split=position(feed, "split", "Post ID")) and "needs the author ID" not in effect("database", method="both")
    assert "cached copy of it" not in effect("popular", method="read", kept=(0, 1, 2)) and "deleted" not in json.dumps([view(feed, learner(feed, m, kept=(0, 1, 2)))["questions"][-4:] for m in METHODS])
    planned = learner(feed, "write", large=position(feed, "large", "Add their posts"))
    assert not any("largest account" in c.say for c in check(feed, planned, counts(sizing(planned, True))).checks)


def test_every_screen_gives_the_same_shard_count(feed):
    for assumptions, cached in itertools.product(situations(feed), (0, 1)):
        values = learner(feed, "read", assumptions, cached=cached)
        assert values["shards_needed"] == sizing(values, bool(cached))[-1]["shards"], (assumptions, cached)
    given = next(q["given"] for q in view(feed, learner(feed, "read", cached=0))["questions"] if q["id"] == "database")
    assert "needs 14 shards" in given


def test_the_answer_passes_or_the_note_says_why(feed):
    for assumptions, method, cached, key in itertools.product(situations(feed), METHODS, (0, 1), (0, 1, 2)):
        values = learner(feed, method, assumptions, split=key, cached=cached)
        result = check(feed, values, counts(sizing(values, bool(cached))))
        assert result.passed or view(feed, values)["key_note"], (assumptions, method, cached, key)


def test_close_to_a_limit_is_called_close(feed):
    def ours(**assumptions):
        q = next(q for q in view(feed, learner(feed, assumptions=assumptions))["questions"] if q.get("first"))
        return next(o["effect"] for o in q["options"] if o["fit"] == "ours")
    assert "right around" in ours(loads_per_post=1.7) and "right around" not in ours(loads_per_post=1)


def test_a_method_that_misses_the_target_is_not_fine(feed):
    now = next(n for n, o in enumerate(next(g for g in feed.design.lesson.steps.goals if g.kind == "consistency").options) if o.text == "Immediately")
    for posts in (1000, 5_000_000):
        q = next(q for q in view(feed, learner(feed, assumptions={"posts_per_day": posts}, consistency=now))["questions"] if q.get("first"))
        assert [o["fit"] for o in q["options"]] == ["ours", "possible", "possible"]


def test_small_numbers_read_well(feed):
    for method in METHODS:
        text = json.dumps(view(feed, learner(feed, method, {"followers": 1, "posts_per_day": 1000})))
        assert not re.search(r"\b1 (new )?(feeds|followers|jobs|posts)\b", text), method


def test_a_small_app_is_not_warned_about_a_hot_shard(feed):
    fits = lambda **how: {o["text"][:7]: o["fit"] for q in view(feed, learner(feed, "read", how))["questions"] if q["id"] == "popular" for o in q["options"]}
    assert fits(posts_per_day=100_000)["Nothing"] == "ours" and fits()["Nothing"] == "poor"


def test_a_shard_key_that_hurts_is_named_before_the_sizes(feed):
    keys = {name: position(feed, "split", name) for name in ("Author", "Created", "Post ID")}
    note = lambda method, name: view(feed, learner(feed, method, split=keys[name]))["key_note"]
    assert note("read", "Post ID") and note("read", "Created") and note("both", "Created")
    assert not note("read", "Author") and not note("both", "Post ID")


def test_a_method_is_never_called_poor(feed):
    """Both have been used at very large scale, and Interview mode accepts either."""
    for assumptions, _, values in every(feed):
        assert {o["fit"] for q in view(feed, values)["questions"] if q.get("first") for o in q["options"]} <= {"ours", "fine"}, assumptions


@pytest.mark.parametrize("method, change, kind, says", [
    ("both", {"app": 1}, "breaks", "app server is a bottleneck"),
    ("both", {"worker": 1}, "breaks", "nobody sees an error"),
    ("both", {"queue": 1}, "breaks", "queue is a single point of failure"),
    ("both", {"cache": 1}, "breaks", "prepared feeds are lost"),
    ("both", {"db": 1}, "breaks", "only place the posts are stored"),
    ("both", {"shards": 2}, "breaks", "Add shards for more storage"),
    ("both", {"app": 2}, "watch", "If one app server fails at peak"),
    ("write", {}, "watch", "largest account needs 5 million feed updates"),
    ("read", {"cache": 0}, "breaks", "database is a bottleneck"),
    ("read", {"cache": 1}, "watch", "Your database can handle the queries without it"),
])
def test_a_weak_design_is_told_what_happens_and_why(feed, method, change, kind, says):
    values = learner(feed, method)
    if "without it" in says:
        change = change | {"shards": 16}
    found = check(feed, values, counts(sizing(values, True)).model_copy(update=change))
    assert any(c.kind == kind and says in c.say for c in found.checks), found.checks
    assert found.passed is (kind != "breaks")


def test_the_shard_key_changes_the_result(feed):
    time, post = (position(feed, "split", x) for x in ("Created", "Post ID"))
    def said(method, key, **change):
        values = learner(feed, method, split=key)
        return check(feed, values, counts(sizing(values, True)).model_copy(update=change))
    assert not said("read", time, shards=9).passed and "date" in said("read", time, shards=9).checks[0].say
    assert not said("read", post).passed and said("both", post).passed  # fan-out on write looks posts up by ID
    assert any("asking every shard" in c.say for c in said("read", post).checks)
    assert not any("asking every shard" in c.say for c in said("both", post).checks)
    with_cache, without = (next(c.say for c in said("read", post, cache=n).checks if c.kind == "breaks") for n in (2, 0))
    assert "Add a cache" not in with_cache and "Add a cache" in without


def draw(values, c):
    """The same design, for the simulator that Interview mode uses."""
    nodes = {"users": ("client", 1), "lb": ("load_balancer", c.lb), "app": ("service", c.app), "db": ("database", c.db)}
    edges = ["users lb", "lb app", "app db"]
    if c.cache:
        nodes["cache"] = ("cache", c.cache)
        edges.append("app cache")
    if not values["by_read"]:
        nodes |= {"queue": ("queue", c.queue), "worker": ("worker", c.worker)}
        edges += ["app queue", "queue worker", "worker cache", "worker db"]
    return Graph(nodes=[Node(id=i, type=kind, label=i, replicas=n, shards=c.shards if i == "db" else 1, standby=i == "db") for i, (kind, n) in nodes.items()],
                 edges=[Edge(source=a, target=b) for a, b in map(str.split, edges)])


@pytest.mark.parametrize("method", METHODS)
def test_both_modes_judge_the_same_design_alike(feed, method):
    """What these steps call a bottleneck or a single point of failure also fails in Interview mode's simulator, and the rest holds."""
    values, actions = learner(feed, method), PROBLEMS["twitter"].actions
    for lb, app_, queue, worker, cache, db, shards in itertools.product((1, 2), (1, 3), (1, 2), (1, 2), (0, 1, 2, 3), (1, 2), (5, 16, 20)):
        if method == "read" and (queue, worker) != (1, 1) or method != "read" and not cache:
            continue
        c = Counts(lb=lb, app=app_, queue=queue, worker=worker, cache=cache, db=db, shards=shards)
        graph, said = draw(values, c), [x.say for x in check(feed, values, c).checks if x.kind == "breaks"]
        warned = [x.say for x in check(feed, values, c).checks if x.kind == "watch"]
        healthy = simulate(graph, actions).success_rate
        assert any("bottleneck" in s for s in said) is (healthy < 0.99), (c, said, healthy)
        if healthy < 0.99:
            continue
        for part, words in {"lb": "load balancer is a single", "app": "app server is a single", "queue": "queue is a single", "worker": "only one worker", "cache": "only one cache"}.items():
            if any(n.id == part for n in graph.nodes):
                survives = simulate(graph, actions, killed=[part]).success_rate >= 0.9
                assert survives or any(words in s for s in said) or any(f"If one {part}" in s for s in warned), (c, part, said, warned)
                assert not survives or not any(words in s for s in said), (c, part, said)


def test_lessons_agree_with_their_results(feed):
    for assumptions, method, values in every(feed):
        for cached in (True, False):
            for s in scenarios(values, cached):
                changed, where = {r.name for r in s.rows if r.now != r.then}, (assumptions, method, cached, s)
                assert ("add more of them" in s.lesson) is ("App server" in changed), where
                assert not re.search(r"more shards|[Oo]nly the database changes", s.lesson) or "Database" in changed, where
                assert "database still has room" not in s.lesson or "Database" not in changed, where
                assert "more workers" not in s.lesson or "Worker" in changed, where
                assert "workers and the cache still have room" not in s.lesson or not {"Worker", "Cache"} & changed, where
                assert "Nothing changes" not in s.lesson or not changed, where
                assert "so the load balancers and app servers stay the same" not in s.lesson or not {"Load balancer", "App server"} & changed, where
                assert cached or "Your cache" not in s.lesson or method != "read", where
                assert method != "read" or not {"Queue", "Worker"} & {r.name for r in s.rows}, where


def test_no_text_is_broken_or_falsely_precise(feed):
    for assumptions, method, values in every(feed):
        rows = sizing(values, True)
        result = check(feed, values, counts(rows))
        for text in [c.say for c in result.checks] + [s.lesson for s in result.scenarios] + [json.dumps(view(feed, values))]:
            assert not re.search(r"\{(?!id\}|account\})\w+\}|\bnan\b|\binf\b|\d\.\d{3,}", text), (assumptions, method, text)


def test_near_a_limit_the_sizes_still_look_right(feed):
    """The rounded division that we show must give the count beside it."""
    for assumptions, method, values in every(feed):
        for r in sizing(values, True):
            for amount, limit in re.findall(r"([\d,.]+) ÷ ([\d,.]+) ", r["why"]):
                need = float(amount.replace(",", "")) / float(limit.replace(",", ""))
                count = r["shards"] if r["part"] == "db" else r["copies"] - r["spares"]
                assert need <= count * 1.21, (assumptions, method, r)


def test_bad_requests_are_refused(preview):
    body = {"assumptions": {}, "target": None, "kept": [0, 1, 2], "choices": {"fanout": 2}}
    no_queue = {"lb": 2, "app": 3, "cache": 2, "db": 2, "shards": 5}
    assert client.post(f"{URL}/design/test", json=body | {"counts": no_queue}).status_code == 422
    assert client.post(f"{URL}/design/test", json=body | {"counts": no_queue | {"queue": 2, "worker": 2}}).json()["passed"]
    assert client.post(f"{URL}/design/test", json=body | {"counts": no_queue, "choices": {"fanout": 0}}).json()["passed"]
    assert client.post(f"{URL}/design", json=body | {"choices": {"fanout": 99, "split": -4}}).status_code == 200  # a saved choice that no longer exists


def test_content_that_does_not_fit_is_refused(feed):
    raw = feed.steps.model_dump(mode="json")
    raw["questions"][0]["first"] = False
    with pytest.raises(ValueError, match="one question comes first"):
        FeedLesson(design=feed.design, steps=FeedSteps.model_validate(raw))


def test_the_review_page_is_up_to_date(feed):
    assert (packs.CONTENT / "twitter" / "REVIEW-STEPS-6-7.md").read_text() == review(feed)
