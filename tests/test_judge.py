"""Checking answers. Prism is always replaced by a stand-in, so these tests spend no credits."""
from types import SimpleNamespace

import pytest
import sarvamai
from fastapi.testclient import TestClient

from app import interpreter
from app.graph import Graph, apply_ops
from app.main import app

client = TestClient(app)
GRAPH = apply_ops(Graph(), interpreter.offline("clients, load balancer, 2 app servers, redis, database", Graph()).ops)[0]
BODY = {"graph": GRAPH.model_dump(), "killed": ["load_balancer"], "answer": "Everything stops"}


@pytest.fixture
def prism(monkeypatch):
    fake = SimpleNamespace(calls=[], effect=0.9, cause=0.9, error=None)

    def create(**kwargs):
        fake.calls.append(kwargs)
        if fake.error:
            raise fake.error
        return SimpleNamespace(answers={"effect": SimpleNamespace(noul=fake.effect),
                                        "cause": SimpleNamespace(noul=fake.cause)})

    monkeypatch.setenv("SARVAM_API_KEY", "test-key")
    monkeypatch.setattr(sarvamai, "SarvamAI", lambda **_: SimpleNamespace(decisions=SimpleNamespace(create=create)))
    return fake


@pytest.mark.parametrize("effect, cause, verdict, words", [
    (0.9, 0.8, "right", "both right"), (0.9, 0.2, "partly", "missed the real cause"),
    (0.1, 0.8, "partly", "found the cause"), (0.1, 0.2, "wrong", "not correct yet")])
def test_our_code_turns_probabilities_into_feedback(prism, effect, cause, verdict, words):
    prism.effect, prism.cause = effect, cause
    said = client.post("/api/judge", json=BODY).json()
    assert said["verdict"] == verdict and words in said["feedback"]


def test_prism_gets_the_simulators_facts_and_the_answer(prism):
    client.post("/api/judge", json={**BODY, "what_happened": "Nothing"})
    call = prism.calls[0]
    assert call["model"] == "sarvam-prism"
    assert call["state"]["attack"].startswith("One copy of Load Balancer failed.")
    assert call["state"]["what_happened"]["outcome_for_users"] == "Create a short URL: 0% succeed. Redirect a short URL: 0% succeed."
    assert "Load Balancer is down" in call["state"]["what_happened"]["events"][0]
    assert call["state"]["learner_answer"] == "Everything stops"


def test_bad_requests_never_reach_prism(prism):
    for change in ({"answer": ""}, {"answer": "x" * 1001}, {"problem": "nope"}):
        assert client.post("/api/judge", json={**BODY, **change}).status_code == 422
    assert prism.calls == []


def test_failures_get_a_helpful_message(prism, monkeypatch):
    prism.error = RuntimeError("boom")
    prism.error.status_code = 402
    response = client.post("/api/judge", json=BODY)
    assert response.status_code == 502 and "credits have run out" in response.json()["detail"]
    monkeypatch.delenv("SARVAM_API_KEY")
    assert client.post("/api/judge", json=BODY).status_code == 503
