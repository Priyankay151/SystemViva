import pytest
from fastapi.testclient import TestClient

from app import interpreter, lessons
from app.graph import Graph, Op, apply_ops
from app.lessons import lesson_for
from app.main import app
from app.problems import PROBLEMS
from app.simulate import Action, simulate
from app.speech import MAX_SPOKEN, sign

client = TestClient(app)
URL = PROBLEMS["url-shortener"].actions
WEB = "clients, load balancer, 3 app servers, redis, database"


def build(text, **replicas):
    graph, _ = apply_ops(Graph(), interpreter.offline(text, Graph()).ops)
    return apply_ops(graph, [Op(op="set_replicas", id=i, replicas=n) for i, n in replicas.items()])[0]


@pytest.mark.parametrize("graph, traffic, killed, lesson", [
    (build(WEB), 1, [], ""),
    (build(WEB), 1, ["app_server"], ""),  # the spare coped
    (build("clients, load balancer, 2 app servers, redis"), 1, [], lessons.NOT_SAVED),
    (build(WEB), 1, ["load_balancer"], lessons.NO_SPARE),
    (build(WEB, app_server=6), 3, ["app_server"], lessons.SPARE_TOO_SMALL),
    (build(WEB, app_server=6), 3, ["redis_cache"], lessons.CACHE_LOST),
    (build(WEB), 10, [], lessons.APP_LIMIT),
    (build(WEB, app_server=50, load_balancer=9), 50, [], lessons.BOTH_LIMITS),
    (build("clients, load balancer, 3 app servers, database"), 3, [], lessons.BOTH_LIMITS),  # the database fills up first
    (build("clients, load balancer, 3 app servers, database", app_server=9), 3, [], lessons.DATABASE_LIMIT),
    (build("clients, app, kafka, worker, database", app_server=3, worker=2), 1, ["worker"], ""),
])
def test_each_failure_gets_its_own_lesson(graph, traffic, killed, lesson):
    if "queue" in [n.type for n in graph.nodes]:
        graph, _ = apply_ops(graph, [Op(op="connect", source="app_server", target="database")])
    result = simulate(graph, URL, traffic, killed)
    assert lesson_for(graph, result, killed) == lesson


def test_a_stopped_queue_and_a_slow_queue_get_different_lessons():
    graph = build("clients, app, kafka, worker, database")
    save = [Action(name="Save", rps=400, writes=True)]
    assert lesson_for(graph, simulate(graph, save, 1, ["worker"]), ["worker"]) == lessons.WORK_STOPPED
    assert lesson_for(graph, simulate(graph, save, 2), []) == lessons.BACKLOG


def test_lessons_are_short_enough_to_speak():
    assert all(len(text) <= MAX_SPOKEN for text in lessons.LESSONS)


def test_fixing_the_design_survives_the_same_attack():
    attack = {"problem": "url-shortener", "killed": ["load_balancer"]}
    before = client.post("/api/attack", json={**attack, "graph": build(WEB).model_dump()}).json()
    assert (before["success_rate"], before["held"], before["lesson"]) == (0, False, lessons.NO_SPARE)
    assert before["signature"] == sign(lessons.NO_SPARE)
    after = client.post("/api/attack", json={**attack, "graph": build(WEB, load_balancer=2).model_dump()}).json()
    assert (after["success_rate"], after["held"], after["lesson"]) == (1, True, "")
