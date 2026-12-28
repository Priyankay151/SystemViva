import pytest
from fastapi.testclient import TestClient

from app import interpreter
from app.attacks import next_attack
from app.graph import Graph, Op, apply_ops
from app.main import app
from app.problems import PROBLEMS
from app.simulate import Action, simulate
from app.speech import sign

client = TestClient(app)
URL, TWITTER = (PROBLEMS[i].actions for i in ("url-shortener", "twitter"))


def build(text):
    return apply_ops(Graph(), interpreter.offline(text, Graph()).ops)[0]


@pytest.fixture
def design():
    return build("clients, load balancer, 2 app servers, redis, database")


def copies(graph, **replicas):
    return apply_ops(graph, [Op(op="set_replicas", id=i, replicas=n) for i, n in replicas.items()])[0]


def test_the_most_damaging_attack_comes_first_and_none_repeats(design):
    used, rates = [], []
    while attack := next_attack(design, URL, used):
        assert attack.id not in used
        used.append(attack.id)
        rates.append(simulate(design, URL, traffic=attack.traffic, killed=attack.killed).success_rate)
    assert used[0] == "kill:load_balancer" and rates[0] == 0
    assert used[-1] == "traffic:50"
    assert rates[:-1] == sorted(rates[:-1])
    assert "kill:app_server" not in used  # it has a spare, so asking would teach nothing


def test_a_design_failing_on_an_ordinary_day_is_asked_about_that_first():
    attack = next_attack(build("clients, app, database"), TWITTER, [])
    assert (attack.id, attack.traffic, attack.killed) == ("traffic:1", 1, [])


def test_a_strong_design_gets_praise_and_a_harder_attack(design):
    strong = copies(design, load_balancer=2, app_server=20, redis_cache=2, database=20)
    attack = next_attack(strong, URL, [])
    assert attack.id == "traffic:50" and attack.question.startswith("Nice work")
    assert next_attack(strong, URL, ["traffic:50"]) is None


def test_the_api_asks_without_giving_away_the_result(design):
    body = {"graph": design.model_dump(), "problem": "twitter"}
    said = client.post("/api/next-attack", json=body).json()
    assert said["attack"]["killed"] == ["load_balancer"]
    assert "success" not in str(said)
    assert said["signature"] == sign(said["attack"]["question"])
    everything = [f"kill:{n.id}" for n in design.nodes] + ["traffic:3", "traffic:10", "traffic:50"]
    assert client.post("/api/next-attack", json={**body, "used": everything}).json()["attack"] is None


def test_questions_are_short_enough_to_speak():
    graph, _ = apply_ops(Graph(), [Op(op="add_node", id="x", type="service", label="W" * 40)])
    for used in ([], ["traffic:1", "kill:x"], ["traffic:1", "kill:x", "traffic:10", "traffic:3"]):
        assert len(next_attack(graph, [Action(name="Use it", rps=1_000_000)], used).question) <= 300


def test_an_empty_or_broken_design_gets_a_helpful_message():
    empty = client.post("/api/next-attack", json={"graph": {}})
    assert empty.status_code == 422 and "Describe your design first" in empty.json()["detail"]
    loop = {"nodes": [{"id": i, "type": "service", "label": i} for i in "ab"],
            "edges": [{"source": "a", "target": "b"}, {"source": "b", "target": "a"}]}
    assert client.post("/api/next-attack", json={"graph": loop}).status_code == 422
