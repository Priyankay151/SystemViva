"""Steps 4 to 7: the learner's own design is tested with the learner's own numbers, and never contradicts the pack."""
import itertools
import json

import pytest
from fastapi.testclient import TestClient

from app import packs, practice
from app import practice_design as steps
from app.main import app
from app.practice_design import Counts, DesignLesson, DesignSteps, known, sizing, view

client = TestClient(app)
URL = "/api/practice/url-shortener/design"
KEPT = [0, 1, 2]


@pytest.fixture
def built():
    return steps.design_lesson("url-shortener")


@pytest.fixture
def preview(monkeypatch):
    monkeypatch.setenv("GUIDE_PREVIEW", "1")


def counts(rows):
    return Counts(**{"cache": 0} | {r["part"]: r["copies"] for r in rows}, shards=rows[-1]["shards"])


def test_nothing_is_shown_before_approval(monkeypatch):
    monkeypatch.delenv("GUIDE_PREVIEW", raising=False)
    monkeypatch.setattr(practice, "approved", lambda built: True)
    monkeypatch.setattr(steps, "approved", lambda built: False)
    assert client.get("/api/practice/url-shortener").json()["design"] is False
    assert client.post(URL, json={"assumptions": {}, "kept": KEPT}).status_code == 404
    assert client.post(f"{URL}/test", json={"assumptions": {}, "kept": KEPT, "counts": {"lb": 1, "app": 1, "cache": 0, "db": 1, "shards": 1}}).status_code == 404


def test_the_first_three_steps_stay_approved():
    assert practice.approved(practice.lesson("url-shortener"))


def test_the_review_page_is_up_to_date(built):
    assert (packs.CONTENT / "url-shortener" / "REVIEW-STEPS-4-7.md").read_text() == steps.review(built)


@pytest.mark.parametrize("assumptions, design", [({}, "simple"), ({"opens_per_link": 200}, "with-cache"), ({"links_per_day": 1e7}, "sharded-store")])
def test_our_answer_is_the_packs_own_design(built, assumptions, design):
    values, d = known(built, assumptions, None, KEPT), built.lesson.pack.designs
    graph = next(x for x in [d.reference, *d.alternatives] if x.id == design).graph
    drawn = {n.id: (n.replicas, n.shards) for n in graph.nodes if n.type != "client"}
    assert {r["part"]: (r["copies"], r["shards"]) for r in sizing(built, values, bool(values["cache_needed"]))} == drawn


@pytest.mark.parametrize("edge", ["low", "high"])
@pytest.mark.parametrize("target", [0.99, 0.999, 0.9999])
@pytest.mark.parametrize("with_cache", [False, True])
def test_our_answer_passes_for_every_allowed_number(built, edge, target, with_cache):
    values = known(built, {i.id: getattr(i, edge) for i in built.lesson.steps.inputs}, target, KEPT)
    result = steps.test(built, values, counts(sizing(built, values, with_cache)))
    assert result.passed and all(c.kind == "works" for c in result.checks), result


def test_a_stricter_target_adds_a_standby_and_not_capacity(built):
    size = lambda target: {r["part"]: r["copies"] for r in sizing(built, known(built, {}, target, KEPT), False)}
    assert size(0.99) == size(0.999) == {"lb": 2, "app": 3, "db": 2} and size(0.9999) == {"lb": 2, "app": 3, "db": 3}


def tried(built, target=None, assumptions=None, **change):
    return steps.test(built, known(built, assumptions or {}, target, KEPT), Counts(**{"lb": 2, "app": 3, "cache": 0, "db": 2, "shards": 1} | change))


@pytest.mark.parametrize("change, kind, says", [
    ({"app": 1}, "breaks", "about 3,500 QPS arrives, and yours can handle about 2,000"), ({"app": 2}, "watch", "about 4 in 10 requests fail"),
    ({"lb": 1}, "breaks", "load balancer is a single point of failure"), ({"db": 1}, "breaks", "only place the data is stored"),
    ({"assumptions": {"years_kept": 10}}, "breaks", "3,600 GB")])
def test_a_weak_design_is_told_what_happens_and_why(built, change, kind, says):
    assert [c.kind for c in tried(built, **change).checks if says in c.say] == [kind]


@pytest.mark.parametrize("change", [{"target": 0.9999}, {"assumptions": {"opens_per_link": 120}}, {"assumptions": {"years_kept": 6}}, {"app": 9}, {"lb": 5}, {"db": 3}])
def test_nobody_fails_over_a_small_difference_in_a_guess(built, change):
    """A design near our own is fine. No made-up precision, such as 99.989% against 99.99%."""
    result = tried(built, **change)
    assert result.passed and not any("Estimated availability" in c.say or "99.98" in c.say for c in result.checks), result


def test_each_change_affects_only_what_it_should(built):
    found = {s.name: {r.name: (r.now, r.then) for r in s.rows} for s in tried(built).scenarios}
    reads, urls, longer, strict = (found[n] for n in ("Read traffic grows 10 times", "Writes grow 10 times, reads stay the same", "You keep data 10 times longer", "The availability target rises to 99.99%"))
    same = lambda rows, part: rows[part][0] == rows[part][1]
    assert not same(reads, "App server") and reads["Cache"][0] == "none"
    assert "shards" in urls["Database"][1] and "Cache" not in urls and "shards" in longer["Database"][1]
    assert same(longer, "App server") and same(longer, "Load balancer")
    assert "shards" not in strict["Database"][1] and not same(strict, "Database")


@pytest.mark.parametrize("urls", [1e3, 1e5, 1e6, 1e7, 1e9])
@pytest.mark.parametrize("opens", [1, 100, 10000])
@pytest.mark.parametrize("years", [1, 5, 50])
@pytest.mark.parametrize("cache", [0, 2])
def test_each_lesson_agrees_with_its_rows(built, urls, opens, years, cache):
    reads, writes, longer, strict = tried(built, assumptions={"links_per_day": urls, "opens_per_link": opens, "years_kept": years}, cache=cache).scenarios
    moved = lambda s: {r.name for r in s.rows if r.now != r.then}
    assert ("you add more of them" in reads.lesson) is ("App server" in moved(reads))
    assert ("add a cache first" in reads.lesson) is any(r.name == "Cache" and r.now == "none" for r in reads.rows)
    assert ("more shards" in reads.lesson) is ("Database" in moved(reads))
    assert ("Sharding helps" in writes.lesson) is ("Database" in moved(writes)) and ("App server" in moved(writes)) is ("you add more of them" in writes.lesson)
    assert moved(longer) == ({"Database"} if "Only the database changes" in longer.lesson else set())
    assert moved(strict) == {"Database"}


def test_the_reason_for_sharding_is_the_real_one(built):
    """Checked by hand from the three inputs, for hundreds of combinations."""
    for urls, opens, busy, years, size in itertools.product((1e3, 5e5, 1e6, 1e7), (1, 100, 200, 5000), (1, 3, 20), (1, 5, 50), (100, 500, 5000)):
        numbers = {"links_per_day": urls, "opens_per_link": opens, "busy_factor": busy, "years_kept": years, "bytes_per_link": size}
        s = tried(built, assumptions=numbers).scenarios[1]
        rows = {r.name: (r.now, r.then) for r in s.rows}
        new_cache = rows.get("Cache", ("",))[0] == "none"
        assert new_cache is ("takes reads away" in s.lesson), numbers
        if rows["Database"][0] == rows["Database"][1]:
            assert "Sharding helps" not in s.lesson and ("still has room for both" in s.lesson) is not new_cache, numbers
        elif "storage is the main" in s.lesson:
            assert urls * 10 * 365 * years * size * 2 / 1e9 > 2000, numbers
        elif "write QPS is the main" in s.lesson:
            assert urls * 10 / 86400 * busy > 5000, numbers
        else:
            assert "the total of reads and writes" in s.lesson, numbers


def test_the_design_test_never_contradicts_itself(built):
    for opens, urls, lb, app, cache, db, shards in itertools.product((100, 117, 200, 1000), (1e6, 1.1e6), (1, 2), (2, 3, 4), (0, 1, 2), (1, 2), (1, 2)):
        said = [(c.kind, c.say) for c in tried(built, assumptions={"opens_per_link": opens, "links_per_day": urls}, lb=lb, app=app, cache=cache, db=db, shards=shards).checks]
        risky = any(k == "breaks" and ("single point" in t or "only one cache" in t) for k, t in said)
        assert risky is not any(t.startswith("No single point") for _, t in said), said
        assert not any(k == "watch" and "Shard the database to add" in t for k, t in said), said


def test_one_cache_server_is_only_a_risk_when_the_database_needs_it(built):
    kind = lambda **more: next(c.kind for c in tried(built, cache=1, **more).checks if "only one cache server" in c.say)
    assert kind() == "watch" and kind(assumptions={"opens_per_link": 1000}, app=20) == "breaks"


def test_just_over_a_limit_does_not_change_the_architecture(built):
    """1.1 million URLs a day needs 2,007 GB against a 2,000 GB guess. That is no reason to shard."""
    values = known(built, {"links_per_day": 1.1e6}, None, KEPT)
    assert values["shards_needed"] == 1 and sizing(built, values, False)[-1]["shards"] == 1
    storage = next(q for q in practice.sheet(built.lesson, {"links_per_day": 1.1e6})["readings"] if q["id"] == "storage")
    assert not any("must be sharded" in o["effect"] for o in storage["options"])


def fits(shown, key):
    return {o["text"]: o["fit"] for q in shown["questions"] if q["id"] == key for o in q["options"]}


def test_advice_follows_the_learners_numbers(built):
    ours, big = (view(built, known(built, a, None, KEPT)) for a in ({}, {"links_per_day": 1e9, "years_kept": 50}))
    assert fits(ours, "database")["Relational, such as PostgreSQL or MySQL"] == fits(big, "database")["Key-value, such as DynamoDB"] == "ours"
    text = json.dumps(big, ensure_ascii=False)
    assert "Yes, 9 characters" in text and "only 35" not in text and "Yes, 7 characters" not in text
    assert "only 35" in json.dumps(ours)


def test_every_question_has_one_answer_of_ours_at_any_size(built):
    for size in (1e3, 1e5, 1e7, 1e9):
        for kept in ([], KEPT, [0, 1, 2, 3, 4, 5]):
            for q in view(built, known(built, {"links_per_day": size}, None, kept))["questions"]:
                assert [o["fit"] for o in q["options"]].count("ours") == 1, q["ask"]


def test_later_steps_follow_the_chosen_features(built):
    without, everything = (view(built, known(built, {}, None, kept)) for kept in ([0, 1], [0, 1, 2, 3, 4, 5]))
    ids = {q["id"] for q in without["questions"]}
    assert "off_call" not in ids and "redirect" not in ids
    kinds = lambda shown: {f["text"]: f["kind"] for f in shown["fields"]}
    assert kinds(without)["Status (active or disabled)"] == "extra" and kinds(everything)["Click count"] == "ours"


def test_bad_requests_are_refused(preview):
    body = {"assumptions": {}, "kept": KEPT, "counts": {"lb": 1, "app": 1, "cache": 0, "db": 1, "shards": 1}}
    assert client.post(f"{URL}/test", json=body).status_code == 200
    for change in ({"target": 0.5}, {"assumptions": {"links_per_day": 1}}, {"counts": body["counts"] | {"app": 0}}, {"counts": body["counts"] | {"db": 11}}):
        assert client.post(f"{URL}/test", json=body | change).status_code == 422


def test_steps_that_disagree_with_the_pack_are_refused(built):
    raw = built.steps.model_dump(mode="json")

    def broken(change, reason):
        copy = json.loads(json.dumps(raw))
        change(copy)
        with pytest.raises(ValueError, match=reason):
            DesignLesson(lesson=built.lesson, steps=DesignSteps.model_validate(copy))
    broken(lambda s: s["questions"][0]["options"][0].update(fit="ours"), "exactly one")
    broken(lambda s: s["decisions"][0].update(question="Which colour?"), "doesn't compare")
    broken(lambda s: s["decisions"][1]["swaps"][0].__setitem__(1, "Yes, {counter_symbols} characters"), "what the pack says")
    broken(lambda s: s["decisions"][0]["changes"]["Key-value, such as DynamoDB"].update(limit="0"), "own answer must stand")
    broken(lambda s: s["parts"][3]["change"].update(note="{nothing}"), "never worked out")


def test_our_choice_is_not_always_in_the_same_place(built):
    places = [[o["fit"] for o in q["options"]].index("ours") for q in view(built, known(built, {}, None, KEPT))["questions"]]
    assert len(set(places)) > 2 and places.count(0) == 0
