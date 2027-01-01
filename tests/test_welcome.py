"""The front page, and the template it shows."""
import re

from fastapi.testclient import TestClient

from app.main import app
from app.packs import load_pack, review, review_designs

client = TestClient(app)


def test_the_front_page_and_interview_mode_have_their_own_addresses():
    assert "welcome.js" in client.get("/").text
    assert "app.js" in client.get("/interview").text


def test_the_path_shows_the_same_sections_as_every_pack():
    steps = client.get("/api/template").json()
    assert [s["step"] for s in steps] == ["Need", "Data", "Draw", "Stress", "Judge"]
    sections = [x for s in steps for x in s["sections"]]
    pack = load_pack("url-shortener")
    titles = re.findall(r"^## \d+\. ([^:\n]+)", review(pack) + "\n" + review_designs(pack), re.M)
    assert [x["name"] for x in sections] == titles
    assert all(x["beginner"] and x["experienced"] for x in sections)


def test_the_front_page_reads_the_progress_that_the_steps_save():
    """Both pages share one saved record, so a renamed field would silently lose the learner's place."""
    steps, front = client.get("/static/build.js").text, client.get("/static/welcome.js").text
    assert "`build:${id}`" in steps and "`build:${id}`" in front
    for field in ("at", "section", "reached", "level"):
        assert f"state.{field} = " in steps and re.search(rf"old\??\.{field}\b", front), field


def test_clearing_a_learners_answers_asks_first_on_both_pages():
    for name in ("build.js", "welcome.js"):
        page = client.get(f"/static/{name}").text
        assert page.index("You can't undo it.") < page.index('button("Clear my answers"')
