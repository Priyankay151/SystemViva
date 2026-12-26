import pytest
from fastapi.testclient import TestClient

from app import interpreter, lessons
from app.graph import Graph, Op, apply_ops
from app.lessons import lesson_for
from app.main import app
from app.simulate import simulate
from app.speech import MAX_SPOKEN, sign

client = TestClient(app)
WEB = "clients, load balancer, 2 app servers, redis, database"


def build(text, **replicas):
    graph, _ = apply_ops(Graph(), interpreter.offline(text, Graph()).ops)
    return apply_ops(graph, [Op(op="set_replicas", id=i, replicas=n) for i, n in replicas.items()])[0]


@pytest.mark.parametrize("graph, rps, traffic, killed, lesson", [
    (build(WEB), 500, 1, [], ""),
    (build(WEB), 500, 1, ["app_server"], ""),  # the spare coped
    (build(WEB), 500, 1, ["load_balancer"], lessons.NO_SPARE),
    (build(WEB), 1500, 1, ["app_server"], lessons.SPARE_TOO_SMALL),
    (build(WEB), 1500, 1, ["redis_cache"], lessons.CACHE_LOST),
    (build(WEB), 500, 10, [], lessons.APP_LIMIT),
    (build(WEB, app_server=20), 500, 50, [], lessons.DATABASE_LIMIT),  # both overloaded, the database far more
    (build("clients, load balancer, app, database", app_server=9), 500, 3, [], lessons.DATABASE_LIMIT),
    (build("clients, app, kafka, worker"), 500, 2, [], lessons.BACKLOG),
    (build("clients, load balancer, app", app_server=50), 500, 110, [], lessons.OTHER_LIMIT),
])
def test_each_failure_gets_its_own_lesson(graph, rps, traffic, killed, lesson):
    result = simulate(graph, base_rps=rps, traffic=traffic, killed=killed)
    assert lesson_for(graph, result, killed) == lesson


def test_lessons_are_short_enough_to_speak():
    assert all(len(text) <= MAX_SPOKEN for text in lessons.LESSONS)


def test_fixing_the_design_survives_the_same_attack():
    attack = {"problem": "url-shortener", "killed": ["load_balancer"]}
    before = client.post("/api/attack", json={**attack, "graph": build(WEB).model_dump()}).json()
    assert (before["success_rate"], before["held"], before["lesson"]) == (0, False, lessons.NO_SPARE)
    assert before["signature"] == sign(lessons.NO_SPARE)
    after = client.post("/api/attack", json={**attack, "graph": build(WEB, load_balancer=2).model_dump()}).json()
    assert (after["success_rate"], after["held"], after["lesson"]) == (1, True, "")
