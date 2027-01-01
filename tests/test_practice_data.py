"""Steps 4 and 5 for a problem whose later steps aren't written yet."""
import json

import pytest
from fastapi.testclient import TestClient

from app import packs
from app.main import app
from app.practice_design import DesignLesson, DesignSteps, approved, design_lesson, known, review, view

client = TestClient(app)
URL = "/api/practice/twitter"


@pytest.fixture
def feed():
    return design_lesson("twitter")


@pytest.fixture
def preview(monkeypatch):
    monkeypatch.setenv("GUIDE_PREVIEW", "1")


def test_nothing_is_shown_before_approval(feed, monkeypatch):
    monkeypatch.delenv("GUIDE_PREVIEW", raising=False)
    if not approved(feed):
        assert client.post(f"{URL}/design", json={"assumptions": {}, "target": None, "kept": []}).status_code == 404


def test_only_the_first_two_design_steps_are_offered(preview, monkeypatch):
    monkeypatch.setattr("app.practice_feed.ready", lambda problem_id: False)  # as if steps 6 and 7 weren't approved
    shown = client.post(f"{URL}/design", json={"assumptions": {}, "target": None, "kept": [0, 1, 2, 3]}).json()
    assert shown["ready"] == 5 and shown["parts"] == shown["writes"] == [] and "sizes" not in shown
    assert {q["section"] for q in shown["questions"]} == {"Data model", "API calls"}
    assert all([o["fit"] for o in q["options"]].count("ours") == 1 for q in shown["questions"])
    counts = {"lb": 1, "app": 1, "cache": 0, "db": 1, "shards": 1}
    assert client.post(f"{URL}/design/test", json={"assumptions": {}, "target": None, "kept": [], "counts": counts}).status_code == 422


def test_it_follows_the_learners_features_and_numbers(feed):
    kinds = lambda kept: {f["text"]: f["kind"] for f in view(feed, known(feed, {}, None, kept))["fields"]}
    assert kinds([0, 1, 2])["Status (active or deleted)"] == "extra" and kinds([0, 1, 2, 3])["Status (active or deleted)"] == "ours"
    assert kinds([0, 1, 2])["Like count"] == "extra" and kinds([0, 1, 2, 5])["Like count"] == "ours"
    again = next(q for q in feed.steps.questions if q.id == "again")
    assert "only within one shard" in next(o.effect for o in again.options if o.fit == "ours")  # sharding by post ID is also accepted
    asked = lambda kept: {q["id"] for q in view(feed, known(feed, {}, None, kept))["questions"]}
    assert asked([0, 1, 2, 3]) - asked([0, 1, 2]) == {"off_call"}
    pages = lambda kept: {o["text"]: o["fit"] for q in view(feed, known(feed, {}, None, kept))["questions"] if q["id"] == "next_page" for o in q["options"]}
    assert sorted(pages([0]).values()) == ["fine", "ours", "poor"] and sorted(pages([0, 4]).values()) == ["ours", "poor", "poor"]  # a ranked feed isn't in time order


def test_later_steps_need_the_components_first(feed):
    raw = feed.steps.model_dump(mode="json")
    raw["questions"][0]["section"] = "Choices"
    with pytest.raises(ValueError, match="components first"):
        DesignLesson(lesson=feed.lesson, steps=DesignSteps.model_validate(json.loads(json.dumps(raw))))


def test_the_review_page_is_up_to_date(feed):
    assert (packs.CONTENT / "twitter" / "REVIEW-STEPS-4-5.md").read_text() == review(feed)
