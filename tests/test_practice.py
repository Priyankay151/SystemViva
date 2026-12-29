"""Building step by step: the learner's own numbers, helpful feedback, and nothing shown before approval."""
import json

import pytest
from fastapi.testclient import TestClient

from app import packs, practice
from app.main import app
from app.practice import Lesson, Steps, check, lesson, read_number, review, tasks, values_for

client = TestClient(app)
URL = "/api/practice/url-shortener"


@pytest.fixture
def built():
    return lesson("url-shortener")


@pytest.fixture
def preview(monkeypatch):
    monkeypatch.setenv("GUIDE_PREVIEW", "1")


def test_nothing_is_shown_before_approval(monkeypatch):
    monkeypatch.delenv("GUIDE_PREVIEW", raising=False)
    monkeypatch.setattr(practice, "approved", lambda built: False)
    assert client.get(URL).status_code == 404
    assert client.post(f"{URL}/numbers", json={"assumptions": {}}).status_code == 404
    assert client.post(f"{URL}/check", json={"assumptions": {}, "task": "opens_busy", "answer": "1"}).status_code == 404
    assert not any(p["guided"] for p in client.get("/api/problems").json())


def test_only_problems_with_steps_are_offered(preview):
    assert {p["id"]: p["guided"] for p in client.get("/api/problems").json()} == {"url-shortener": True, "twitter": False}
    assert client.get("/api/practice/twitter").status_code == client.get("/api/practice/..%2Fguide").status_code == 404


def test_the_review_page_is_up_to_date(built):
    assert (packs.CONTENT / "url-shortener" / "REVIEW-STEPS.md").read_text() == review(built)


def test_numbers_follow_the_learners_assumptions(built):
    ours = {t["id"]: t for t in tasks(built, {})}
    assert ours["opens_busy"]["answer"] == "3,472 QPS" and "one is enough" in ours["opens_busy"]["meaning"]
    theirs = {t["id"]: t for t in tasks(built, {"links_per_day": 100_000_000})}
    assert theirs["opens_busy"]["answer"] == "347,222 QPS" and "can't handle this alone" in theirs["opens_busy"]["meaning"]
    assert "must be sharded" in theirs["storage_gb"]["meaning"] and "too short" in theirs["links_total"]["meaning"]
    assert "100 million" in theirs["creates_average"]["hints"][1]
    assert "Writes are a big share" in {t["id"]: t for t in tasks(built, {"opens_per_link": 1})}["opens_average"]["meaning"]


def test_our_own_numbers_never_contradict_the_pack(built):
    """The pack says no cache and no shards at this size, so the steps must say the same."""
    values = values_for(built, {})
    for task in built.steps.tasks:
        if task.rule and task.id != "opens_average":
            assert packs.work_out(task.rule.amount, values) <= packs.work_out(task.rule.limit, values)


@pytest.mark.parametrize("answer, right, says", [
    ("3472", True, "one is enough"), ("3.5k", True, ""), ("3000", True, ""), ("4000", True, ""), ("3,472 a second", True, ""), ("1000000*100/86400*3", True, ""),
    ("1157", False, "That's the average"), ("35", False, "That's the peak write QPS"), ("34,722", False, "10 times too big"),
    ("347", False, "10 times too small"), ("900", False, "too low"), ("9000", False, "too high")])
def test_answers_get_useful_feedback(built, answer, right, says):
    found = check(built, {}, "opens_busy", answer)
    assert found.right is right and says in found.say


def test_a_right_answer_is_right_for_every_allowed_assumption(built):
    for edge in ("low", "high"):
        assumptions = {i.id: getattr(i, edge) for i in built.steps.inputs}
        values = values_for(built, assumptions)
        for task in built.steps.tasks:
            assert check(built, assumptions, task.id, f"{values[task.id]:.12f}").right


@pytest.mark.parametrize("text, number", [("1.8 billion", 1.8e9), ("2 lakh", 2e5), ("18,25,00,000", 182_500_000), ("5 crore", 5e7),
                                          ("912 GB", 912), ("0.9 TB", 900), ("1/4", 0.25), (".5", 0.5), ("(2+3)*4", 20)])
def test_numbers_can_be_typed_the_way_people_write_them(text, number):
    assert read_number(text) == pytest.approx(number)


@pytest.mark.parametrize("text", ["abc", "", "-5", "3 or 4", "1/0", "9**9**9", "((((", "1 2 3", "__import__('os')"])
def test_anything_else_is_refused_politely(built, text):
    with pytest.raises(ValueError, match="Type one number"):
        check(built, {}, "opens_busy", text)


def test_bad_requests_are_refused(preview):
    def post(path, **body):
        return client.post(f"{URL}/{path}", json=body)
    assert post("numbers", assumptions={"links_per_day": 5}).json()["detail"] == "New URLs per day: choose between 1,000 and 1 billion."
    assert post("numbers", assumptions={"limit_database": 5}).status_code == 422
    assert post("check", assumptions={}, task="nothing", answer="5").status_code == 422
    assert post("check", assumptions={}, task="opens_busy", answer="9" * 61).status_code == 422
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
    broken(lambda s: s["tasks"][0]["hints"].__setitem__(0, "{nothing}"), "never worked out")
    broken(lambda s: s["tasks"][0]["traps"][0].update(formula="creates_average"), "same as the right answer")


def test_a_change_after_approval_needs_approval_again(built, tmp_path, monkeypatch):
    monkeypatch.setattr(packs, "CONTENT", tmp_path)
    (tmp_path / "url-shortener").mkdir()
    (tmp_path / "url-shortener" / "approval.json").write_text(json.dumps({"designs": {"fingerprint": "kept"}}))
    assert not practice.approved(built)
    practice.main(["approve", "url-shortener"])
    assert practice.approved(built) and packs._approvals("url-shortener")["designs"] == {"fingerprint": "kept"}
    changed = built.model_copy(deep=True)
    changed.steps.tasks[0].hints[0] = "Something else."
    assert not practice.approved(changed)
