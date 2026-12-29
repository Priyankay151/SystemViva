"""The scorecard. Prism is always replaced by a stand-in, so these tests spend no credits."""
from types import SimpleNamespace

import pytest
import sarvamai
from fastapi.testclient import TestClient

from app import interpreter, scorecard
from app.graph import Graph, apply_ops
from app.limits import MAX_SCORECARDS
from app.main import app

client = TestClient(app)


def design(text, graph=None):
    return apply_ops(graph or Graph(), interpreter.offline(text, graph or Graph()).ops)[0].model_dump()


ONE = design("clients, load balancer, 2 app servers, redis, database")
TWO = {**ONE, "nodes": [{**n, "replicas": 2} for n in ONE["nodes"]]}
FIXED = {"traffic": 1, "killed": ["load_balancer"], "graph": ONE, "answer": "Everything stops. There is only one.",
         "fixes": [{"said": "Add a second load balancer", "graph": TWO}]}
BODY = {"graph": TWO, "said": ["Clients hit a load balancer, then two app servers."], "rounds": [FIXED]}


@pytest.fixture
def prism(monkeypatch):
    fake = SimpleNamespace(calls=[], score=3.4, quote="w2", error=None, scores={})

    def create(**kwargs):
        fake.calls.append(kwargs)
        if fake.error:
            raise fake.error
        return SimpleNamespace(answers={
            name: SimpleNamespace(score=fake.scores.get(name[:-6], fake.score), choice=fake.quote)
            for name in kwargs["questions"]})

    monkeypatch.setenv("SARVAM_API_KEY", "test-key")
    monkeypatch.setattr(sarvamai, "SarvamAI", lambda **_: SimpleNamespace(decisions=SimpleNamespace(create=create)))
    return fake


def card(**changes):
    response = client.post("/api/score", json={**BODY, **changes})
    assert response.status_code == 200, response.text
    data = response.json()
    return {s["id"]: s for s in data["skills"]}, data


def test_scores_levels_and_quotes(prism):
    skills, _ = card()
    assert list(skills) == ["requirements", "structure", "scaling", "failures", "explanation"]
    assert skills["failures"]["score"] == 3
    assert skills["failures"]["level"] == scorecard.SKILLS["failures"][2][3]
    assert skills["failures"]["quote"] == "Everything stops."  # w1 is the design


def test_an_untested_skill_is_never_scored(prism):
    skills, _ = card()
    assert skills["scaling"]["score"] is None and "Not tested yet" in skills["scaling"]["level"]
    assert not any(name.startswith("scaling") for name in prism.calls[0]["questions"])


@pytest.mark.parametrize("fixes", [[], [{"said": "Add a cache", "graph": ONE}]])
def test_no_high_score_while_the_attack_still_works(prism, fixes):
    prism.score = 4
    skills, _ = card(rounds=[{**FIXED, "fixes": fixes}])
    assert skills["failures"]["score"] == 2 and skills["structure"]["score"] == 4


@pytest.mark.parametrize("raw, points", [(-1, 0), (0.4, 0), (2.5, 3), (9, 4)])
def test_scores_stay_on_the_scale(prism, raw, points):
    prism.score = raw
    assert card()[0]["structure"]["score"] == points


@pytest.mark.parametrize("choice", ["none", "w99", "I am great"])
def test_a_quote_the_learner_never_said_is_not_shown(prism, choice):
    prism.quote = choice
    assert all(s["quote"] == "" for s in card()[0].values())


def test_no_quote_is_shown_as_evidence_for_nothing(prism):
    prism.scores = {"requirements": 0}
    skills, _ = card()
    assert skills["requirements"]["quote"] == "" and skills["structure"]["quote"]


def test_facts_come_from_the_simulator(prism):
    card(rounds=[{**FIXED, "before": 1, "what_happened": "Nothing"}])
    attack = prism.calls[0]["state"]["attacks"][0]
    assert attack["what_happened"]["outcome_for_users"] == "Create a short URL: 0% succeed. Redirect a short URL: 0% succeed."
    assert attack["after_the_learners_fix"] == "Create a short URL: 100% succeed. Redirect a short URL: 100% succeed."


def test_the_tip_is_for_the_weakest_skill_and_can_be_spoken(prism):
    prism.scores = {"explanation": 1}
    _, data = card()
    assert data["tip"] == scorecard.TIPS["explanation"]
    from app.speech import check_line
    check_line(data["tip"], data["signature"])
    prism.scores, prism.score = {}, 4
    data = card()[1]
    untested = [x["id"] for x in data["skills"] if x["score"] is None]
    assert untested and data["tip"] == scorecard.TIPS[untested[0]]  # "you did well on every skill" would be untrue
    calm = {**FIXED, "killed": [], "graph": TWO, "fixes": []}  # tests scaling, and holds
    assert card(rounds=[FIXED, calm])[1]["tip"] == scorecard.ALL_GOOD


def test_hindi_sentences_are_split_exactly():
    text = "सब कुछ बंद हो जाएगा। क्योंकि load balancer एक ही है। Uptime 99.9 रहेगा"
    parts = scorecard.sentences(text)
    assert len(parts) == 3 and all(p in text for p in parts)


def test_bad_requests_never_reach_prism(prism):
    broken = {**ONE, "edges": [{"source": "client", "target": "ghost"}]}
    for change in ({"rounds": []}, {"rounds": [FIXED] * 11}, {"said": ["x" * 1001]}, {"graph": broken},
                   {"rounds": [{**FIXED, "graph": broken}]}):
        assert client.post("/api/score", json={**BODY, **change}).status_code == 422
    assert prism.calls == []


def test_failures_limits_and_offline(prism, monkeypatch):
    prism.error = RuntimeError("boom")
    for _ in range(MAX_SCORECARDS):
        assert client.post("/api/score", json=BODY).status_code == 502
    assert client.post("/api/score", json=BODY).status_code == 429
    monkeypatch.delenv("SARVAM_API_KEY")
    assert client.post("/api/score", json=BODY).status_code == 503


def test_levels_fit_one_translation_and_need_no_signature(monkeypatch):
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    for line in scorecard.LINES:
        response = client.post("/api/translate", json={"text": line, "language": "hi-IN"})
        assert response.status_code == 503  # allowed, then stopped only because there is no key


def test_more_traffic_with_a_failure_tests_both_skills(prism):
    both = {**FIXED, "traffic": 10, "killed": ["load_balancer"], "fixes": []}
    skills, _ = card(rounds=[both])
    assert skills["scaling"]["score"] is not None and skills["failures"]["score"] is not None
