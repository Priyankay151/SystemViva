import pytest
from fastapi.testclient import TestClient

from app import interpreter
from app.graph import Graph, Op, apply_ops
from app.main import app
from app.simulate import simulate

DESIGN = "Clients hit a load balancer, then two app servers, a Redis cache and a database"


@pytest.fixture(autouse=True)
def no_key(monkeypatch):
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)


@pytest.fixture
def design():
    graph, skipped = apply_ops(Graph(), interpreter.offline(DESIGN, Graph()).ops)
    assert skipped == []
    return graph


def test_offline_parser_builds_expected_design(design):
    assert {(e.source, e.target) for e in design.edges} == {
        ("client", "load_balancer"), ("load_balancer", "app_server"),
        ("app_server", "redis_cache"), ("app_server", "database")}
    assert design.node("app_server").replicas == 2


def test_normal_traffic_is_fine(design):
    result = simulate(design)
    assert result.success_rate == 1
    assert result.nodes["database"].load == 100


def test_losing_the_cache_overloads_the_database(design):
    assert simulate(design, traffic=3).success_rate == 1
    result = simulate(design, traffic=3, killed=["redis_cache"])
    assert result.nodes["database"].status == "overloaded"
    assert result.success_rate == pytest.approx(0.6667, abs=1e-3)


def test_replica_survives_a_kill_but_single_part_does_not(design):
    assert simulate(design, killed=["app_server"]).success_rate == 1
    assert simulate(design, killed=["load_balancer"]).success_rate == 0
    fixed, _ = apply_ops(design, [Op(op="set_replicas", id="load_balancer", replicas=2)])
    assert simulate(fixed, killed=["load_balancer"]).success_rate == 1


def test_queue_protects_callers_from_slow_workers():
    graph, _ = apply_ops(Graph(), interpreter.offline("client, app, kafka, worker", Graph()).ops)
    result = simulate(graph, traffic=2)
    assert result.nodes["worker"].status == "overloaded"
    assert result.success_rate == 1


def test_bad_operations_are_skipped_not_applied(design):
    graph, skipped = apply_ops(design, [
        Op(op="connect", source="database", target="client"), Op(op="connect", source="ghost", target="database"),
        Op(op="add_node", id="database", type="database")])
    assert graph == design
    assert len(skipped) == 3


def test_model_reply_is_validated():
    good = '{"ops":[{"op":"add_node","id":"db","type":"database","label":"DB","replicas":1,"source":"","target":""}],"reply":"ok"}'
    assert interpreter.parse_reply(good).ops[0].id == "db"
    for bad in ("", "sorry", '{"ops":[{"op":"explode"}]}'):
        with pytest.raises(interpreter.InterpreterError):
            interpreter.parse_reply(bad)


def test_api_round_trip():
    client = TestClient(app)
    said = client.post("/api/say", json={"text": DESIGN}).json()
    assert len(said["graph"]["nodes"]) == 5
    assert client.post("/api/attack", json={"graph": said["graph"], "traffic": 10}).json()["success_rate"] < 1
    assert client.post("/api/say", json={"text": ""}).status_code == 422
    loop = {"nodes": [{"id": i, "type": "service", "label": i} for i in "ab"],
            "edges": [{"source": "a", "target": "b"}, {"source": "b", "target": "a"}]}
    assert client.post("/api/attack", json={"graph": loop}).status_code == 422
