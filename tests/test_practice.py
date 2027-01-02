"""Building step by step: the learner's own numbers, helpful feedback, and nothing shown before approval."""
import json

import pytest
from fastapi.testclient import TestClient

from app import packs, practice
from app.main import app
from app.practice import Lesson, Steps, lesson, review, sheet, values_for
from app.problems import DRAFTS

client = TestClient(app)
URL = "/api/practice/url-shortener"


@pytest.fixture
def built():
    return lesson("url-shortener")


@pytest.fixture
def feed():
    return lesson("twitter")


@pytest.fixture
def preview(monkeypatch):
    monkeypatch.setenv("GUIDE_PREVIEW", "1")


def test_nothing_is_shown_before_approval(monkeypatch):
    monkeypatch.delenv("GUIDE_PREVIEW", raising=False)
    monkeypatch.setattr(practice, "approved", lambda built: False)
    assert client.get(URL).status_code == 404
    assert client.post(f"{URL}/numbers", json={"assumptions": {}}).status_code == 404
    assert not any(p["guided"] for p in client.get("/api/problems").json())


def test_only_problems_with_steps_are_offered(preview):
    assert {p["id"]: (p["guided"], p["steps"]) for p in client.get("/api/problems").json() if p["id"] not in DRAFTS} == {"url-shortener": (True, 10), "twitter": (True, 10)}
    assert client.get("/api/practice/twitter").status_code == 200 and client.get("/api/practice/nothing").status_code == client.get("/api/practice/..%2Fguide").status_code == 404


def test_the_review_page_is_up_to_date(built):
    assert (packs.CONTENT / "url-shortener" / "REVIEW-STEPS.md").read_text() == review(built)


def fits(built, reading, **assumptions):
    found = next(q for q in sheet(built, assumptions)["readings"] if q["id"] == reading)
    means = next(q for q in built.steps.sheet.readings if q.id == reading).options
    return {m.means: (o["fit"], o["effect"]) for m, o in zip(means, found["options"], strict=True)}


def test_the_estimates_follow_the_learners_assumptions(built):
    answers = lambda **a: {f["id"]: f["answer"] for f in sheet(built, a)["figures"]}
    assert answers() == {"peak_total": "3,500 QPS", "creates_busy": "35 QPS", "storage_indexed": "1,800 GB"}
    assert answers(links_per_day=1e8)["peak_total"] == "350,000 QPS"
    assert any("1,157 × 3 = 3,472 QPS" in line for line in sheet(built, {})["figures"][0]["working"])  # exact, one click away


def test_what_a_number_means_follows_too(built):
    ours, big = fits(built, "traffic"), fits(built, "traffic", links_per_day=1e8)
    assert ours["within"][0] == "ours" and ours["over"][0] == "poor" and "one is enough" in ours["over"][1]
    assert big["over"][0] == "ours" and big["within"][0] == "poor" and "can't handle this alone" in big["within"][1]


@pytest.mark.parametrize("urls, right, close", [(8e5, "within", False), (9.5e5, "within", True), (1.1e6, "within", True), (1.3e6, "within", True), (1.4e6, "over", False)])
def test_close_to_a_limit_the_other_answer_is_close_too(built, urls, right, close):
    """Storage limit: 2,000 GB. 1.1 million URLs a day needs 2,007 GB, which is no reason to call anyone wrong."""
    found = fits(built, "storage", links_per_day=urls)
    other = "over" if right == "within" else "within"
    assert found[right][0] == "ours" and found[other][0] == ("fine" if close else "poor")


def test_twitter_compares_building_a_feed_with_preparing_it(feed):
    assert {f["id"]: f["answer"] for f in sheet(feed, {})["figures"]} == {
        "peak_total": "3,600 QPS", "build_queries": "69,000 QPS", "cache_work": "42,000 QPS", "storage_gb": "9,100 GB"}
    right = lambda name, **a: next(means for means, (fit, _) in fits(feed, name, **a).items() if fit == "ours")
    assert [right(q) for q in ("build", "storage", "updates", "large")] == ["over", "over", "within", "over"]
    assert right("updates", loads_per_post=1000, followers=1) == "over"  # feed loads use the cache too
    assert right("build", posts_per_day=1e5) == right("storage", posts_per_day=1e5) == "within"  # a small app needs neither
    assert right("updates", followers=1000) == "over"
    assert (packs.CONTENT / "twitter" / "REVIEW-STEPS.md").read_text() == review(feed)


def test_a_problem_without_later_steps_says_what_beginners_see(feed):
    raw = feed.steps.model_dump(mode="json") | {"focus": None}
    with pytest.raises(ValueError, match="beginners"):
        Lesson(pack=feed.pack, steps=Steps.model_validate(raw))


def test_bad_requests_are_refused(preview):
    def post(path, **body):
        return client.post(f"{URL}/{path}", json=body)
    assert post("numbers", assumptions={"links_per_day": 5}).json()["detail"] == "New URLs per day: choose between 1,000 and 1 billion."
    assert post("numbers", assumptions={"limit_database": 5}).status_code == 422
    with pytest.raises(ValueError):
        values_for(lesson("url-shortener"), {"links_per_day": float("nan")})


def test_steps_that_disagree_with_the_pack_are_refused(built):
    raw = built.steps.model_dump(mode="json")

    def broken(change, reason):
        copy = json.loads(json.dumps(raw))
        change(copy)
        with pytest.raises(ValueError, match=reason):
            Lesson(pack=built.pack, steps=Steps.model_validate(copy))
    broken(lambda s: s["features"].pop(0), "pack's actions")
    broken(lambda s: s["goals"].pop(), "every goal")
    broken(lambda s: s["goals"][3]["options"][1]["sets"].update(target=0.9), "doesn't match the pack")
    broken(lambda s: s["goals"][0]["options"][0].update(fit="ours"), "exactly one")
    broken(lambda s: s["sheet"]["readings"][0].update(ask="{nothing}"), "never worked out")
    broken(lambda s: s["sheet"]["readings"][0]["options"][1].update(means="over"), "one option for each case")
    broken(lambda s: s["sheet"]["readings"][0].update(limit="1"), "within the limit")
    broken(lambda s: s["sheet"]["figures"][0]["steps"].pop(), "must end with the figure")


def test_a_change_after_approval_needs_approval_again(built, tmp_path, monkeypatch):
    monkeypatch.setattr(packs, "CONTENT", tmp_path)
    (tmp_path / "url-shortener").mkdir()
    (tmp_path / "url-shortener" / "approval.json").write_text(json.dumps({"designs": {"fingerprint": "kept"}}))
    assert not practice.approved(built)
    practice.main(["approve", "url-shortener"])
    assert practice.approved(built) and packs._approvals("url-shortener")["designs"] == {"fingerprint": "kept"}
    changed = built.model_copy(deep=True)
    changed.steps.sheet.matter = "Something else."
    assert not practice.approved(changed)
