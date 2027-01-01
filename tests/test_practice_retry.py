"""The changed retry problem: what each change affects, worked out from the learner's own design."""
import itertools
import json

import pytest
from fastapi.testclient import TestClient

from app import packs, practice, practice_design, practice_run
from app import practice_retry as retry
from app.main import app
from app.practice_design import Counts

client = TestClient(app)
URL = "/api/practice/url-shortener/retry"
PLAIN, CACHED = Counts(lb=2, app=3, cache=0, db=2, shards=1), Counts(lb=2, app=3, cache=2, db=2, shards=1)


@pytest.fixture
def built():
    return retry.retry_lesson("url-shortener")


def about(built, assumptions=None, choices=None):
    return retry.known(built, assumptions or {}, None, [0, 1, 2], choices or {})


def needs(built, change, counts, **more):
    return {r["id"]: r["need"] for r in retry.compare(built, change, about(built, **more), counts, {})}


def row(built, change, counts, part, guesses=None, **more):
    return next(r for r in retry.compare(built, change, about(built, **more), counts, guesses or {}) if r["id"] == part)


def test_nothing_is_shown_before_approval(monkeypatch):
    monkeypatch.delenv("GUIDE_PREVIEW", raising=False)
    for earlier in (practice, practice_design, practice_run):
        monkeypatch.setattr(earlier, "approved", lambda built: True)
    monkeypatch.setattr(retry, "approved", lambda built: False)
    body = {"assumptions": {}, "kept": [0, 1, 2], "counts": PLAIN.model_dump()}
    assert client.get("/api/practice/url-shortener").json()["retry"] is False
    assert client.post(URL, json=body).status_code == 404
    monkeypatch.setattr(retry, "approved", lambda built: True)
    assert client.get("/api/practice/url-shortener").json()["retry"] is True
    assert client.post(URL, json=body).status_code == 200


def test_the_review_page_is_up_to_date(built):
    assert (packs.CONTENT / "url-shortener" / "REVIEW-RETRY.md").read_text() == retry.review(built)


def test_the_two_changes_stress_different_components(built):
    """What the owner approved: reads need app servers, bulk creates need shards for storage."""
    assert needs(built, "reads", CACHED) == {"lb": "same", "app": "more", "cache": "same", "db": "more"}
    assert needs(built, "writes", CACHED) == {"lb": "same", "app": "same", "cache": "same", "db": "more"}
    assert "the reason is storage" in " ".join(retry.bottleneck(retry.grown(built.steps.changes[1], about(built)), CACHED))
    reads, writes = ({r["part"]: (r["copies"], r["shards"]) for r in retry.test(built, c, about(built), CACHED, CACHED, {})["sizes"]} for c in ("reads", "writes"))
    assert (reads["app"], reads["cache"], reads["db"]) == ((20, 1), (2, 1), (2, 2)) and (writes["app"], writes["db"]) == ((3, 1), (2, 10))


def test_the_answer_follows_their_own_design(built):
    assert needs(built, "reads", Counts(lb=2, app=40, cache=2, db=2, shards=4)) == dict.fromkeys(("lb", "app", "cache", "db"), "same")
    assert "cache" not in needs(built, "reads", PLAIN)
    small = {"links_per_day": 1000}
    assert set(needs(built, "writes", PLAIN, assumptions=small).values()) == {"same"}
    assert "already too small before" in row(built, "reads", Counts(lb=2, app=1, cache=0, db=2, shards=1), "app", assumptions={"opens_per_link": 300})["load"]


def test_close_to_the_limit_either_prediction_is_right(built):
    """35,000 QPS is just over what 17 app servers handle."""
    for guess in ("more", "same"):
        found = row(built, "reads", CACHED.model_copy(update={"app": 17}), "app", {"app": guess})
        assert found["need"] == "close" and found["right"] and "either answer is fine" in found["load"]
    two = row(built, "reads", Counts(lb=2, app=2, cache=2, db=2, shards=1), "app", assumptions={"opens_per_link": 8})
    assert two["need"] == "close" and "if one fails" in two["load"]  # 2,800 QPS fits on two, not on one


def test_a_poor_shard_key_is_the_real_problem(built):
    options = next(q for q in built.design.steps.questions if q.id == "split").options
    for i, option in enumerate(options):
        for counts in (Counts(lb=2, app=3, cache=0, db=2, shards=9), Counts(lb=2, app=3, cache=2, db=2, shards=9)):
            found = row(built, "reads", counts, "db", choices={"split": i})
            assert ("hange the shard key" in found["why"]) == (option.fit != "ours")
            assert found["step"] == (6 if option.fit == "ours" else 4)


def test_the_new_design_is_tested_with_the_new_traffic(built):
    values = about(built)
    good = retry.test(built, "reads", values, CACHED, Counts(lb=2, app=20, cache=2, db=2, shards=2), {})
    assert good["passed"] and not any("already had room" in c["say"] for c in good["checks"])
    assert not retry.test(built, "reads", values, CACHED, CACHED, {})["passed"]
    extra = retry.test(built, "writes", values, CACHED, Counts(lb=4, app=3, cache=2, db=2, shards=10), {})
    assert extra["passed"] and [c["say"] for c in extra["checks"] if "already had room" in c["say"]] == ["You added load balancers, but they already had room for this change. Extra servers cost money, so say why you want them."]


def test_our_own_sizes_always_pass(built):
    for change, opens, links, with_cache in itertools.product(("reads", "writes"), (1, 3, 100, 3000), (1000, 1e6, 1e8, 1e9), (False, True)):
        values = about(built, {"opens_per_link": opens, "links_per_day": links})
        before = retry.our_counts(built, values, with_cache)
        later = retry.grown(retry.find(built, change), values)
        after = retry.our_counts(built, later, with_cache or bool(later["cache_needed"]))
        found = retry.test(built, change, values, before, after, {})
        assert found["passed"], (change, opens, links, found["checks"])
        assert not any("already had room" in c["say"] for c in found["checks"]), (change, opens, links, before, after, found["checks"])


def test_the_predict_screen_does_not_give_the_answer_and_bad_input_is_refused(monkeypatch):
    monkeypatch.setenv("GUIDE_PREVIEW", "1")
    body = {"assumptions": {}, "kept": [0, 1, 2], "counts": CACHED.model_dump()}
    shown = client.post(URL, json=body).json()
    assert [p["id"] for p in shown["parts"]] == ["lb", "app", "cache", "db"] and "need" not in json.dumps(shown["parts"])
    assert [f["changed"] for f in shown["changes"][0]["figures"]] == [True, False, False]
    later = body | {"later": CACHED.model_dump()}
    assert client.post(URL, json=later | {"change": "nope"}).status_code == 422
    assert client.post(URL, json=later | {"change": "reads", "guesses": {"app": "maybe"}}).status_code == 422
    assert client.post("/api/practice/twitter/retry", json=body).status_code == 404


def test_it_agrees_with_the_simulator_for_many_designs(built):
    """One screen must never say that a component has room while the next one calls it a bottleneck."""
    words = {"lb": "load balancer", "app": "app server", "cache": "cache", "db": "database"}
    for links, opens, change, split in itertools.product((1000, 1e6, 2e8), (1, 3, 100, 160, 200), ("reads", "writes"), (0, 1, 2)):
        values = about(built, {"links_per_day": links, "opens_per_link": opens}, {"split": split})
        later = retry.grown(retry.find(built, change), values)
        need = retry.our_counts(built, later, True)
        for counts in (Counts(lb=1, app=1, cache=0, db=1, shards=1), Counts(lb=2, app=40, cache=1, db=2, shards=3), need,
                       need.model_copy(update={"cache": 1}), need.model_copy(update={"cache": 0, "shards": max(1, need.shards // 2)})):
            rows = {r["id"]: r for r in retry.compare(built, change, values, counts, {})}
            said = [c.say for c in practice_design.test(built.design, later, counts).checks if c.kind == "breaks"]
            for part, r in rows.items():
                if r["need"] == "same":
                    assert not any(f"The {words[part]} is a bottleneck" in x for x in said), (links, opens, change, split, counts, part, said)
                    assert "add" not in r["why"].lower().replace("adds", "").replace("they add about", ""), r["why"]


def test_an_overloaded_cache_sends_the_reads_to_the_database(built):
    found = {r["id"]: r for r in retry.compare(built, "reads", about(built, {"opens_per_link": 200}), Counts(lb=2, app=45, cache=1, db=2, shards=3), {})}
    assert found["cache"]["need"] == found["db"]["need"] == "more" and "Your cache is overloaded" in found["db"]["why"]


def test_what_the_change_hardly_touches_is_never_a_wrong_guess(built):
    values = {"links_per_day": 1e7, "opens_per_link": 1000}
    assert row(built, "writes", Counts(lb=8, app=192, cache=1, db=2, shards=14), "cache", assumptions=values)["need"] == "close"


def test_reading_from_replicas_counts(built):
    many = Counts(lb=2, app=20, cache=0, db=8, shards=1)
    assert row(built, "reads", many, "db")["need"] == "more"
    found = row(built, "reads", many, "db", choices={"reads": 2})
    assert found["need"] == "close" and "replicas" in found["load"] and "shards split" not in found["why"]


def test_a_date_as_the_shard_key_leads_to_the_data_model(built):
    found = row(built, "writes", CACHED, "db", choices={"split": 0})
    assert found["step"] == 4 and found["review"] and "your shard key is a date" in found["why"]


def test_the_bottleneck_gives_the_real_reason(built):
    values = about(built)
    writes = " ".join(retry.bottleneck(retry.grown(retry.find(built, "writes"), values), CACHED))
    assert "the reason is storage. Its QPS is within the limit." in writes
    tied = retry.bottleneck(retry.grown(retry.find(built, "reads"), about(built, choices={"split": 2})), Counts(lb=2, app=3, cache=0, db=2, shards=4))
    assert any(x.startswith("App server:") for x in tied) and any(x.startswith("Database:") for x in tied)


def test_it_says_that_more_shards_cannot_help_only_when_that_is_true(built):
    """With a poor shard key, 10 shards still fix a storage problem."""
    for split, change, links, opens in itertools.product((0, 1, 2), ("reads", "writes"), (1e5, 1e6, 2e7, 2e8), (1, 100)):
        values = about(built, {"links_per_day": links, "opens_per_link": opens}, {"split": split})
        later = retry.our_counts(built, retry.grown(retry.find(built, change), values), True)
        for shards in (1, later.shards):
            found = retry.test(built, change, values, CACHED, later.model_copy(update={"shards": shards}), {})
            many = retry.test(built, change, values, CACHED, later.model_copy(update={"shards": 1_000_000}), {})
            assert found["key_problem"] == (not found["passed"] and not many["passed"]), (split, change, links, opens, shards, found["checks"])
    storage = retry.test(built, "writes", about(built, choices={"split": 0}), CACHED, CACHED, {})
    assert not storage["passed"] and not storage["key_problem"]


def test_replicas_are_treated_the_same_on_every_screen(built):
    for reads, cache, db in itertools.product((0, 2), (0, 2), (2, 4, 8)):
        values, counts = about(built, choices={"reads": reads}), Counts(lb=2, app=20, cache=cache, db=db, shards=1)
        need, tested = row(built, "reads", counts, "db", choices={"reads": reads})["need"], retry.test(built, "reads", values, counts, counts, {})
        first = retry.bottleneck(retry.grown(retry.find(built, "reads"), values), counts)[0]
        assert (need == "more") == (not tested["passed"]) == first.startswith("The bottleneck is the database"), (reads, cache, db, need, tested["checks"], first)
    dated = row(built, "writes", Counts(lb=2, app=40, cache=2, db=2, shards=200), "db", assumptions={"links_per_day": 2e7, "opens_per_link": 1}, choices={"split": 0, "reads": 0})
    assert dated["need"] == "more"  # replicas don't take writes


def test_an_overloaded_cache_gives_one_figure_with_any_shard_key(built):
    counts = Counts(lb=2, app=45, cache=1, db=2, shards=3)
    for split in (0, 2):
        values = about(built, {"opens_per_link": 200}, {"split": split})
        found = retry.test(built, "reads", values, counts, counts, {})
        assert "69,000 QPS" in found["predictions"][-1]["load"] and any("69,000 QPS" in c["say"] for c in found["checks"] if "shard is a bottleneck" in c["say"])
