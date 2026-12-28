"""Steps 4 to 7: the learner's own design is tested with the learner's own numbers, and never contradicts the pack."""
import json

import pytest
from fastapi.testclient import TestClient

from app import packs, practice
from app import practice_design as steps
from app.main import app
from app.practice_design import Counts, DesignLesson, DesignSteps, known, sizing, too_few, view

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
    assert result.passed and not result.extra, result


def test_the_spares_sum_agrees_with_the_packs():
    for need, spares in ((1, 1), (2, 1), (4, 2), (18, 3)):
        assert too_few(need, spares, 0.99) == pytest.approx(1 - packs.enough_running(need, need + spares, 0.99))


@pytest.mark.parametrize("change, says", [
    ({"app": 1}, "3,507 requests a second arrive, but yours can handle 2,000"), ({"app": 2}, "If one app server dies, only about 57%"),
    ({"lb": 1}, "If your only load balancer dies, nothing works"), ({"db": 1}, "kept in only one place")])
def test_a_weak_design_is_told_exactly_what_is_wrong(built, change, says):
    result = steps.test(built, known(built, {}, None, KEPT), Counts(**{"lb": 2, "app": 3, "cache": 0, "db": 2, "shards": 1} | change))
    assert not result.passed and any(says in c.say for c in result.checks if not c.ok)


def test_the_learners_own_target_counts(built):
    ours = Counts(lb=2, app=3, cache=0, db=2, shards=1)
    result = steps.test(built, known(built, {}, 0.9999, KEPT), ours)
    assert not result.passed and "Your target is 99.99%" in result.checks[-1].say


def test_links_must_fit(built):
    result = steps.test(built, known(built, {"years_kept": 10}, None, KEPT), Counts(lb=2, app=3, cache=0, db=2, shards=1))
    assert not result.passed and any("3,650 GB" in c.say for c in result.checks if not c.ok)


def test_too_many_parts_pass_but_are_pointed_out(built):
    result = steps.test(built, known(built, {}, None, KEPT), Counts(lb=2, app=9, cache=0, db=2, shards=1))
    assert result.passed and "3 app servers" in result.extra


def fits(shown, key):
    return {o["text"]: o["fit"] for q in shown["questions"] if q["id"] == key for o in q["options"]}


def test_advice_follows_the_learners_numbers(built):
    ours, big = (view(built, known(built, a, None, KEPT)) for a in ({}, {"links_per_day": 1e9, "years_kept": 50}))
    assert fits(ours, "database")["Relational, such as PostgreSQL or MySQL"] == fits(big, "database")["Key-value, such as DynamoDB"] == "ours"
    text = json.dumps(big, ensure_ascii=False)
    assert "Yes, 9 symbols" in text and "only 35" not in text and "Yes, 7 symbols" not in text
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
    assert kinds(without)["Whether the link is on or off"] == "extra" and kinds(everything)["How many times it was opened"] == "ours"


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
    broken(lambda s: s["decisions"][1]["swaps"][0].__setitem__(1, "Yes, {counter_symbols} symbols"), "what the pack says")
    broken(lambda s: s["decisions"][0]["changes"]["Key-value, such as DynamoDB"].update(limit="0"), "own answer must stand")
    broken(lambda s: s["parts"][3]["change"].update(note="{nothing}"), "never worked out")


def test_our_choice_is_not_always_in_the_same_place(built):
    places = [[o["fit"] for o in q["options"]].index("ours") for q in view(built, known(built, {}, None, KEPT))["questions"]]
    assert len(set(places)) > 2 and places.count(0) == 0
