import re

import pytest
from fastapi.testclient import TestClient

from app import interpreter
from app.graph import Graph, apply_ops
from app.main import app
from app.problems import DEFAULT, PROBLEMS

client = TestClient(app)


@pytest.fixture(autouse=True)
def no_key(monkeypatch):
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)


def test_the_page_gets_every_problem():
    listed = client.get("/api/problems").json()
    assert [p["id"] for p in listed] == ["url-shortener", "twitter"]
    assert listed[0]["id"] == DEFAULT
    assert all(p["title"] and p["brief"] and p["needs"] for p in listed)


@pytest.mark.parametrize("problem", PROBLEMS.values(), ids=lambda p: p.id)
def test_problems_do_not_give_away_parts(problem):
    text = " ".join([problem.brief, *problem.needs]).lower()
    # "app" and "service" are ordinary words here, so only the other kinds of part count.
    kinds = [pattern for kind, _, pattern in interpreter._WORDS if kind not in ("service", "client")]
    assert not any(re.search(pattern, text) for pattern in kinds)


@pytest.mark.parametrize("problem", PROBLEMS.values(), ids=lambda p: p.id)
def test_a_sensible_design_survives_normal_traffic_but_not_ten_times_more(problem):
    graph, _ = apply_ops(Graph(), interpreter.offline(
        "clients, load balancer, 2 app servers, redis, database", Graph()).ops)
    next(n for n in graph.nodes if n.type == "database").shards = 1 if problem.id == "url-shortener" else 5  # feeds built on read need more
    next(n for n in graph.nodes if n.type == "cache").replicas = 1 if problem.id == "url-shortener" else 2  # one lookup for each query it saves
    body = {"graph": graph.model_dump(), "problem": problem.id}
    normal = client.post("/api/attack", json=body).json()
    assert normal["success_rate"] == 1
    assert normal["nodes"]["client"]["load"] == problem.normal_rps
    assert client.post("/api/attack", json={**body, "traffic": 10}).json()["success_rate"] < 0.99


def test_unknown_problems_are_refused():
    assert client.post("/api/attack", json={"graph": {}, "problem": "nope"}).status_code == 422
    assert client.post("/api/say", json={"text": "app", "problem": "nope"}).status_code == 422


def test_the_interviewer_is_told_the_problem(monkeypatch):
    asked = []
    monkeypatch.setenv("SARVAM_API_KEY", "test-key")
    monkeypatch.setattr(interpreter, "ask_sarvam", lambda messages: asked.append(messages) or
                        '{"add_parts":[{"id":"app","type":"service"}],"reply":"ok"}')
    assert client.post("/api/say", json={"text": "an app", "problem": "twitter"}).status_code == 200
    assert PROBLEMS["twitter"].brief in asked[0][0]["content"]
