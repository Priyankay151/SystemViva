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


def test_a_problem_is_not_offered_step_by_step_before_it_is_ready():
    assert not any(p["guided"] for p in client.get("/api/problems").json())
