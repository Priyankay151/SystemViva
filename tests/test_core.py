import pytest
from fastapi.testclient import TestClient

from app import interpreter
from app.graph import Graph, Op, apply_ops
from app.main import app
from app.problems import PROBLEMS
from app.simulate import Action, simulate

URL = PROBLEMS["url-shortener"].actions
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
    result = simulate(design, URL)
    assert result.success_rate == 1
    assert result.nodes["database"].load == pytest.approx(35 + 3472 * 0.2)  # every write, and the reads the cache misses


def test_losing_the_cache_overloads_the_database(design):
    design, _ = apply_ops(design, [Op(op="set_replicas", id="app_server", replicas=6)])
    assert simulate(design, URL, traffic=3).success_rate == 1
    result = simulate(design, URL, traffic=3, killed=["redis_cache"])
    assert result.nodes["database"].status == "overloaded"
    assert result.success_rate == pytest.approx(5000 / 10521, abs=1e-3)


def test_replica_survives_a_kill_but_single_part_does_not(design):
    design, _ = apply_ops(design, [Op(op="set_replicas", id="app_server", replicas=3)])
    assert simulate(design, URL, killed=["app_server"]).success_rate == 1
    assert simulate(design, URL, killed=["load_balancer"]).success_rate == 0
    fixed, _ = apply_ops(design, [Op(op="set_replicas", id="load_balancer", replicas=2)])
    assert simulate(fixed, URL, killed=["load_balancer"]).success_rate == 1


def test_queue_protects_callers_from_slow_workers():
    graph, _ = apply_ops(Graph(), interpreter.offline("client, app, kafka, worker, database", Graph()).ops)
    result = simulate(graph, [Action(name="Save", rps=1000, writes=True)])
    assert result.nodes["worker"].status == "overloaded"
    assert result.success_rate == 1


def test_bad_operations_are_skipped_not_applied(design):
    graph, skipped = apply_ops(design, [
        Op(op="connect", source="database", target="client"), Op(op="connect", source="ghost", target="database"),
        Op(op="add_node", id="database", type="database")])
    assert graph == design
    assert len(skipped) == 3


PARTS = '"add_parts":[{"id":"app","type":"service","label":"App","replicas":2},{"id":"db","type":"database","label":"DB","replicas":1}]'
COMPLETE = '{' + PARTS + ',"connect":[{"source":"app","target":"db"}],"reply":"ok"}'
UNCONNECTED = '{' + PARTS + ',"connect":[],"reply":"ok"}'
EMPTY = '{"add_parts":[],"connect":[],"reply":"Go on"}'


@pytest.fixture
def model(monkeypatch):
    """Replaces the Sarvam call: hands out the queued answers and records what was asked."""
    queue, asked = [], []

    def ask(messages):
        asked.append(messages)
        answer = queue.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(interpreter, "ask_sarvam", ask)
    return queue, asked


def edges_after(result, graph=None):
    return [(e.source, e.target) for e in apply_ops(graph or Graph(), result.ops)[0].edges]


def test_model_reply_is_validated():
    assert [op.op for op in interpreter.parse_reply(COMPLETE).ops] == ["add_node", "add_node", "connect"]
    for bad in ("", "sorry", '{"add_parts":[{"id":"x","type":"spaceship"}]}'):
        with pytest.raises(interpreter.InterpreterError):
            interpreter.parse_reply(bad)


def test_complete_answer_needs_one_call(model):
    queue, asked = model
    queue.append(COMPLETE)
    assert edges_after(interpreter.with_sarvam("app uses db", Graph())) == [("app", "db")]
    assert len(asked) == 1


@pytest.mark.parametrize("first", [UNCONNECTED, EMPTY])
def test_incomplete_answer_is_asked_again_once(model, first):
    queue, asked = model
    queue += [first, COMPLETE]
    assert edges_after(interpreter.with_sarvam("app uses db", Graph())) == [("app", "db")]
    assert len(asked) == 2


@pytest.mark.parametrize("second", [EMPTY, "sorry", interpreter.InterpreterError("down")])
def test_a_worse_second_answer_is_ignored(model, second):
    queue, asked = model
    queue += [UNCONNECTED, second]
    assert len(interpreter.with_sarvam("app and db", Graph()).ops) == 2
    assert len(asked) == 2


def test_no_change_to_an_existing_design_is_not_asked_again(model, design):
    queue, asked = model
    queue.append(EMPTY)
    assert interpreter.with_sarvam("The cache helps reads", design).ops == []
    assert len(asked) == 1


def test_unhooking_a_part_by_accident_is_caught(design):
    cut = interpreter.Interpretation(ops=[Op(op="disconnect", source="app_server", target="redis_cache")])
    assert "redis_cache" in interpreter.problem_with(cut, design)
    removed = interpreter.Interpretation(ops=[Op(op="remove_node", id="redis_cache")])
    assert interpreter.problem_with(removed, design) == ""


def test_worked_examples_are_valid_and_fully_connected():
    for _, before, answer in interpreter._EXAMPLES:
        result = answer.to_interpretation()
        assert apply_ops(before, result.ops)[1] == []
        assert interpreter.problem_with(result, before) == ""


def test_browsers_check_for_a_new_page_and_script():
    client = TestClient(app)
    for path in ("/", "/static/app.js"):
        assert client.get(path).headers["cache-control"] == "no-cache"


def test_api_round_trip():
    client = TestClient(app)
    said = client.post("/api/say", json={"text": DESIGN}).json()
    assert len(said["graph"]["nodes"]) == 5
    assert client.post("/api/attack", json={"graph": said["graph"], "traffic": 10}).json()["success_rate"] < 1
    assert client.post("/api/say", json={"text": ""}).status_code == 422
    loop = {"nodes": [{"id": i, "type": "service", "label": i} for i in "ab"],
            "edges": [{"source": "a", "target": "b"}, {"source": "b", "target": "a"}]}
    assert client.post("/api/attack", json={"graph": loop}).status_code == 422
