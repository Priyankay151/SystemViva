"""Rules from docs/FEEDBACK.md that code can check, for every problem that has steps. A new problem is covered as soon as its files exist."""
import itertools
import json
import re
from functools import cache

import pytest

from app import packs, practice, practice_design, practice_run
from app.practice_design import Counts, sizing

PROBLEMS = sorted(p.parent.name for p in packs.CONTENT.glob("*/practice-run.json"))
DESIGNS = [Counts(lb=lb, app=app, cache=cache, db=db, shards=shards)
           for lb, app, cache, db, shards in itertools.product((1, 2), (1, 2, 4), (0, 1, 2), (1, 2, 3), (1, 3))]


@pytest.fixture(params=PROBLEMS)
def built(request):
    return practice_run.run_lesson(request.param)


def situations(built):
    """Our numbers, each input at its smallest, largest and slightly higher, then all of them together."""
    default = practice.values_for(built.design.lesson, {})
    inputs = {i.id: (i.low, i.high, min(i.high, default[i.id] * 1.1), min(i.high, default[i.id] * 1.6)) for i in built.design.lesson.steps.inputs}
    yield {}
    yield from ({name: value} for name, values in inputs.items() for value in values)
    yield from ({name: values[k] for name, values in inputs.items()} for k in (0, 1))


def known(built, assumptions, target=None):
    kept = [i for i, f in enumerate(built.design.lesson.steps.features) if f.kind != "extra"]
    return practice_design.known(built.design, assumptions, target, kept)


@cache
def _results(problem):
    built, found = practice_run.run_lesson(problem), []
    for assumptions in situations(built):
        values = known(built, assumptions)
        for counts in DESIGNS:
            found.append((assumptions, counts, practice_design.test(built.design, values, counts), practice_run.view(built, practice_run.known(built, values, counts, {}))))
    return found


def results(built):
    return _results(built.steps.id)


def test_there_is_a_problem_to_check():
    assert "url-shortener" in PROBLEMS


def test_no_step_talks_about_something_the_design_does_not_have(built):
    for assumptions, counts, _, run in results(built):
        right = [o["effect"] for q in run["questions"] if q["fact"] for o in q["options"] if o["fit"] == "ours"]
        facts = [text for title, text in run["recap"] if "next" not in title] + [p["does"] for p in run["diagram"]["parts"]] + right
        for text in facts:
            assert counts.db > 1 or not re.search(r"until failover|over to (a|the) standby|[Tt]he standby has|standby databases? serves?", text), (assumptions, counts, text)
            assert counts.db > 1 or "because replication copies" not in text, (assumptions, counts, text)
            assert counts.cache or not re.search(r"[Yy]our cache|in the cache until", text), (assumptions, counts, text)


def test_no_two_steps_disagree(built):
    for assumptions, counts, tested, run in results(built):
        said = [(c.kind, c.say) for c in tested.checks]
        overloaded = any(kind == "breaks" and "bottleneck" in say for kind, say in said)
        assert ("overloaded at your peak" in json.dumps(run)) is overloaded, (assumptions, counts, said)
        assert tested.passed is all(kind != "breaks" for kind, _ in said)
        risky = any(kind == "breaks" and ("single point" in say or "only one cache" in say) for kind, say in said)
        assert risky is not any(say.startswith("No single point") for _, say in said), (assumptions, counts, said)


def test_what_if_lessons_agree_with_their_results(built):
    for assumptions in situations(built):
        for cached in (False, True):
            for s in practice_design.scenarios(built.design, known(built, assumptions), cached):
                changed = {r.name for r in s.rows if r.now != r.then}
                assert cached or "Your cache" not in s.lesson, (assumptions, s)
                assert "add more of them" not in s.lesson or "App server" in changed, (assumptions, s)
                assert not re.search(r"[Oo]nly the database changes|more shards|Sharding helps", s.lesson) or "Database" in changed, (assumptions, s)
                assert "database still has room" not in s.lesson or "Database" not in changed, (assumptions, s)


def test_being_just_over_a_limit_never_changes_the_architecture(built):
    default = practice.values_for(built.design.lesson, {})
    if sizing(built.design, known(built, {}), False)[-1]["shards"] == 1:
        for i in built.design.lesson.steps.inputs:
            more = known(built, {i.id: min(i.high, default[i.id] * 1.1)})
            assert more["shards_needed"] == 1, i.id


def test_the_sheet_agrees_with_the_later_steps(built):
    """One right answer each time. Mixing up two numbers is always wrong. The sheet never says "shard" when the design step says one server."""
    lesson = built.design.lesson
    for assumptions in situations(built):
        found = practice.sheet(lesson, assumptions)
        for q, now in zip(lesson.steps.sheet.readings, found["readings"], strict=True):
            fit = {o.means: shown["fit"] for o, shown in zip(q.options, now["options"], strict=True)}
            assert list(fit.values()).count("ours") == 1 and fit["never"] == "poor", (assumptions, q.id)
            if q.limit == "server_gb" and fit["over"] == "ours":
                assert known(built, assumptions)["shards_needed"] > 1, assumptions


def test_the_estimates_fit_on_one_short_sheet(built):
    found = practice.sheet(built.design.lesson, {})
    assert len(found["figures"]) <= 5 and all(f["drives"] for f in found["figures"]) and found["skip"]


def test_no_result_shows_precision_a_guess_cannot_have(built):
    for assumptions, counts, tested, run in results(built):
        for text in [c.say for c in tested.checks] + [s.lesson for s in tested.scenarios] + [text for _, text in run["recap"]]:
            assert not re.search(r"\d\.\d{3,}|\d\d\.\d+ QPS|(?<!99)\.\d{2,}%", text), (assumptions, counts, text)


def test_every_step_says_where_why_and_how():
    steps = [x for stage in json.loads((packs.CONTENT / "template.json").read_text()) for x in stage["sections"]]
    assert len(steps) == 10
    for step in steps:
        assert step["uses"].endswith(".") and step["why"].endswith(".") and 2 <= len(step["how"]) <= 3 and len(step["why"]) < 160, step["name"]
        assert set(re.findall(r"\{(\w+)\}", step["uses"])) <= {"estimates", "design"}, step["name"]
        assert not re.search(r"\bURLs?\b|redirect|tweet", json.dumps(step)), f"{step['name']}: this text is shared by every problem"


def test_a_close_result_stays_close_everywhere(built):
    lesson = built.design.lesson
    for assumptions in situations(built):
        values = practice.values_for(lesson, assumptions)
        for q in lesson.steps.sheet.readings:
            share, now = packs.work_out(q.amount, values) / packs.work_out(q.limit, values), practice.reading(q, values)
            close = 1 / packs.ROUGH <= share <= packs.ROUGH
            effects = {o["effect"] for o, option in zip(now["options"], q.options, strict=True) if option.means != "never"}
            assert (now["keep"] == packs.fill(q.keep_near, values)) is close and len(effects) == 1, (assumptions, q.id)


def test_every_request_can_be_followed_through_every_design(built):
    """The path uses only arrows and components in their design. A component that no request reaches wouldn't be needed."""
    for assumptions, counts, _, run in results(built):
        arrows, reached = {(e.source, e.target) for e in practice_design._graph(counts).edges}, set()
        for walk in run["walks"]:
            been, text = ["users"], json.dumps(walk)
            for hop in walk["hops"]:
                assert any((a, hop["at"]) in arrows for a in been), (counts, walk["id"], hop["at"])
                assert hop["at"] not in been, (counts, walk["id"], hop["at"])
                # Another component with an arrow from here could look right, so we must say why it isn't.
                other = {b for a, b in arrows if a in been and b not in been and b != hop["at"]}
                assert other <= set(hop["not_yet"]), (counts, walk["id"], hop["at"], other)
                # A component that this request never reaches needs its real reason, whenever it is chosen.
                never = {p for p in ("cache", "db") if getattr(counts, p)} - {h["at"] for h in walk["hops"]}
                assert never <= {p for h in walk["hops"] for p in h["not_yet"]}, (counts, walk["id"], never)
                been.append(hop["at"])
            assert {"db", "cache"} & set(been)
            reached |= set(been)
            assert counts.shards > 1 or "shard only" not in text, (counts, text)
            assert counts.db > 1 or not re.search(r"\b[Aa] standby|the standby|replica first", text), (counts, text)
        assert reached == {"users"} | {part for part in ("lb", "app", "cache", "db") if getattr(counts, part)}, counts


def test_the_trace_follows_the_shard_key_they_chose(built):
    q = next(q for q in built.design.steps.questions if q.id == "split")
    counts = practice_design.Counts(lb=2, app=1, cache=2, db=3, shards=3)
    for i, option in enumerate(q.options):
        shown = practice_run.view(built, practice_run.known(built, known(built, {}), counts, {"split": i}))
        text = json.dumps([shown["walks"], shown["diagram"]])
        assert ("asks one shard only" in text) is (option.fit == "ours") and ("every shard" in text) is (option.fit != "ours"), option.text
        assert "picks a healthy app server" not in text, "They have only one app server"


def test_every_step_agrees_about_the_load_on_a_shard(built):
    """A key that reads don't carry leaves every read on every shard, and a date sends all new writes to one shard."""
    key, inputs = next(q for q in built.design.steps.questions if q.id == "split"), built.design.lesson.steps.inputs
    for i, option in enumerate(key.options):
        effects = practice_design.shard_key(built.design, {"split": i})
        assert bool(effects["other_key"]) is (option.fit != "ours") and bool(effects["time_key"]) is ("new writes" in option.effect), option.text
        for assumptions in ({}, {inputs[0].id: inputs[0].high}, {inputs[0].id: inputs[0].high, inputs[1].id: inputs[1].low}):
            for cache_servers, shards in ((0, 1), (0, 3), (200, 12), (200, 300)):
                counts = practice_design.Counts(lb=100_000, app=1_000_000, cache=cache_servers, db=2, shards=shards)
                values = known(built, assumptions) | effects
                later = practice_run.known(built, values, counts, {"split": i})
                shown, tested = practice_run.view(built, later), practice_design.test(built.design, values, counts)
                full = practice_design.shard_load(values, shards, bool(cache_servers)) > values["limit_database"] * packs.ROUGH
                assert any("bottleneck" in c.say and ("shard" in c.say.split(".")[0] or "database" in c.say.split(".")[0]) for c in tested.checks) is full, (option.text, assumptions, counts)
                assert (later["limits"]["db"] < 1) is full
                if effects["other_key"]:
                    said = json.dumps([shown["walks"], shown["recap"], [o for q in shown["questions"] if q["id"] == "growth_fix" for o in q["options"]], [c.say for c in tested.checks]])
                    assert "sharding splits both" not in said and "split the load across more databases" not in said, (option.text, counts)
    same = known(built, {})
    assert practice_design.shard_load(same, 4, False) == pytest.approx(same["total_busy"] / 4)
