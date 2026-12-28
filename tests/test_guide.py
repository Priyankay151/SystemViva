"""How-to pages: hidden until approved, complete, and right about their numbers."""
import json

import pytest
from fastapi.testclient import TestClient

from app import guide
from app.guide import Page, load_page, page_numbers, table_rows
from app.main import app
from app.packs import design_numbers, load_pack

client = TestClient(app)


@pytest.fixture
def raw():
    return json.loads((guide.CATALOGUE / "caching" / "page.json").read_text())


@pytest.fixture
def unapproved(monkeypatch):
    monkeypatch.delenv("GUIDE_PREVIEW", raising=False)
    monkeypatch.setattr(guide, "page_approved", lambda page: False)


def test_learners_cannot_see_a_page_before_it_is_approved(unapproved, monkeypatch):
    assert client.get("/api/guide").json() == []
    assert client.get("/api/guide/caching").status_code == 404
    monkeypatch.setenv("GUIDE_PREVIEW", "1")
    assert client.get("/api/guide").json() == [{"id": "caching", "title": "Caching"}]
    assert client.get("/api/guide/caching").json()["approved"] is False


def test_the_answer_for_a_problem_waits_for_its_own_approval(monkeypatch):
    monkeypatch.delenv("GUIDE_PREVIEW", raising=False)
    monkeypatch.setattr(guide, "page_approved", lambda page: True)
    monkeypatch.setattr(guide, "is_approved", lambda pack, stage: False)
    assert client.get("/api/guide/caching").json()["problems"] == []
    monkeypatch.setattr(guide, "is_approved", lambda pack, stage: True)
    [found] = client.get("/api/guide/caching").json()["problems"]
    assert found["use"] == "later" and found["when"] == "Opens near 1.4 times our busiest traffic."


def test_unknown_names_are_not_looked_up_on_disk(monkeypatch):
    monkeypatch.setenv("GUIDE_PREVIEW", "1")
    for name in ("nothing", "..%2Furl-shortener", "topics.json"):
        assert client.get(f"/api/guide/{name}").status_code == 404


def test_a_change_after_approval_hides_the_page_again(raw, tmp_path, monkeypatch):
    monkeypatch.setattr(guide, "CATALOGUE", tmp_path)
    (tmp_path / "caching").mkdir()
    file = tmp_path / "caching" / "page.json"
    file.write_text(json.dumps(raw))
    assert not guide.page_approved(load_page("caching"))
    guide.approve_page("caching")
    assert guide.page_approved(load_page("caching"))
    raw["meaning"] = "Something else."
    file.write_text(json.dumps(raw))
    assert not guide.page_approved(load_page("caching"))


def test_caching_numbers_checked_by_hand():
    page = load_page("caching")
    n = page_numbers(page)
    assert n["enough_hits"] == pytest.approx(2 / 7) and n["faster_from"] == pytest.approx(3 / 16) and n["memory_gb"] == 10
    assert table_rows(page)[2] == ["80%", "1,400 a second", "14.2 ms", "20"]
    d = design_numbers(load_pack("url-shortener"))  # the page says these come from the URL shortener
    assert (n["hit_ms"], n["plain_ms"]) == (d["open_cache_ms"], d["open_ms"])
    assert n["miss_ms"] == d["open_ms"] + d["trip_ms"] + d["cache_ms"] and n["database_limit"] == d["limit_database"]


def test_mistakes_in_a_page_are_refused(raw):
    def broken(change, reason):
        copy = json.loads(json.dumps(raw))
        change(copy)
        with pytest.raises(ValueError, match=reason):
            Page.model_validate(copy)
    broken(lambda p: p["by_shape"].pop(), "every type of problem")
    broken(lambda p: p["quiz"][0]["options"][0].update(right=True), "Exactly one answer")
    broken(lambda p: p["sources"].pop(), "Sources and their use")
    broken(lambda p: p["troubles"][0].update(sources=["nobody"]), "Sources and their use")
    broken(lambda p: p["paths"][0].update(ms="made_up"), "never worked out")
    broken(lambda p: p.update(id="magic"), "isn't in the catalogue")
