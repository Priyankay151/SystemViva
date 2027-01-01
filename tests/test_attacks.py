from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import interpreter, interview
from app.attacks import Attack, next_attack
from app.graph import Graph, Op, apply_ops
from app.main import app
from app.problems import PROBLEMS
from app.simulate import Action, simulate
from app.speech import sign

client = TestClient(app)
URL = PROBLEMS["url-shortener"].actions


def build(text):
    return apply_ops(Graph(), interpreter.offline(text, Graph()).ops)[0]


@pytest.fixture
def design():
    return build("clients, load balancer, 3 app servers, redis, database")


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
    attack = next_attack(build("clients, app, database"), URL, [])
    assert (attack.id, attack.traffic, attack.killed) == ("traffic:1", 1, [])


def test_a_strong_design_gets_praise_and_a_harder_attack(design):
    strong = copies(design, load_balancer=2, app_server=20, redis_cache=2, database=20)
    attack = next_attack(strong, URL, [])
    assert attack.id == "traffic:50" and attack.question.startswith("Nice work")
    assert next_attack(strong, URL, ["traffic:50"]) is None


def test_the_api_asks_without_giving_away_the_result(design):
    body = {"graph": design.model_dump(), "problem": "url-shortener"}
    said = client.post("/api/next-attack", json=body).json()
    assert said["attack"]["killed"] == ["database"]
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


def ranked(graph, used=()):
    built = interview.interview("url-shortener")
    return next_attack(graph, URL, list(used), interview.attacks_for(built, graph), [f.action for f in built.flows])


def order(graph):
    used = []
    while attack := ranked(graph, used):
        used.append(attack.id)
    return used


def test_attacks_follow_the_owners_order(design):
    assert order(design)[:4] == ["kill:database", "kill:load_balancer", "traffic:3", "traffic:10"]
    assert "kill:app_server" not in order(design)  # the spare copes, so asking would teach nothing


def test_what_breaks_redirects_comes_before_what_breaks_creates():
    built, graph = interview.interview("url-shortener"), build("clients, load balancer, 3 app servers, redis, database")
    first, later = Attack(id="a", killed=["load_balancer"], question="?"), Attack(id="b", killed=["database"], question="?")
    rates = {a.name: a.rate for a in simulate(graph, URL, killed=["database"]).actions}
    assert rates["Redirect a short URL"] < 1
    creates_first = [f.action for f in built.flows][::-1]
    assert next_attack(graph, URL, [], [later, first], creates_first).id == "b"


def test_losing_a_cache_is_asked_only_when_the_cache_is_to_blame(design):
    assert not any("+kill" in i for i in order(design))  # 10 times the traffic already breaks this design by itself
    leans_on_cache = copies(design, load_balancer=2, app_server=20, database=2)
    assert "traffic:10+kill:redis_cache" in order(leans_on_cache)


def test_components_off_the_list_come_last_and_praise_is_earned(design):
    queued, _ = apply_ops(design, [Op(op="add_node", id="queue", type="queue", label="Kafka")])
    built = interview.interview("url-shortener")
    assert interview.attacks_for(built, queued)[-1].id == "kill:queue"
    used = order(design)
    assert "traffic:50" not in used  # it still fails at 3 times the traffic
    strong = copies(design, load_balancer=2, app_server=20, redis_cache=2, database=20)
    assert ranked(strong).question.startswith("Nice work")


def test_the_screen_can_show_every_ranked_attack():
    page = (Path(__file__).parent.parent / "static" / "interview.html").read_text()
    for a in interview.interview("url-shortener").attacks:
        assert a.times is None or f'<option value="{a.times}">' in page


def test_the_api_uses_the_order_only_once_approved(design, monkeypatch):
    monkeypatch.delenv("GUIDE_PREVIEW", raising=False)
    body = {"graph": design.model_dump()}
    monkeypatch.setattr(interview, "approved", lambda _: True)
    said = client.post("/api/next-attack", json=body).json()["attack"]
    assert said["id"] == "kill:database" and "takes writes" in said["question"]
    monkeypatch.setattr(interview, "approved", lambda _: False)
    assert client.post("/api/next-attack", json=body).json()["attack"]["id"] == "kill:load_balancer"


def test_a_failure_that_changes_nothing_is_never_asked_about():
    """The learner would rightly say that the spare takes over, and still be told to fix it."""
    busy = copies(build("clients, load balancer, 1 app server, database"), load_balancer=2)
    assert simulate(busy, URL).success_rate < 0.99
    assert order(busy) == ["traffic:1", "kill:database", "kill:app_server"]  # no spare load balancer to lose, and no extra traffic
    standby = copies(build("clients, load balancer, 1 app server, database"))
    standby.node("database").replicas, standby.node("database").standby = 2, True
    assert "kill:database" not in order(standby)
