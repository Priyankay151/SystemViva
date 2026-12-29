"""What our code does to the model's answer, so the diagram holds what the learner said and nothing else."""
from pathlib import Path

import pytest

from app.graph import Graph, Node, Op, apply_ops, say_back
from app.speech import MAX_SPOKEN
from app.interpreter import Interpretation, add_standby, drop_unsaid, offline


@pytest.fixture
def base():
    return apply_ops(Graph(), offline("clients, load balancer, app server, database", Graph()).ops)[0]


def standby(base, text, ops=()):
    graph = apply_ops(base, add_standby(Interpretation(ops=list(ops), reply=""), text, base).ops)[0]
    return graph.node("database").replicas, graph.node("database").standby


CACHE = [Op(op="disconnect", source="app_server", target="database"), Op(op="add_node", id="cache", type="cache", label="Cache"),
         Op(op="connect", source="app_server", target="cache"), Op(op="connect", source="cache", target="database"),
         Op(op="set_replicas", id="app_server", replicas=3)]


def test_a_part_nobody_mentioned_is_left_out(base):
    result = drop_unsaid(Interpretation(ops=CACHE, reply=""), "3 app servers because one may fail", base)
    graph, skipped = apply_ops(base, result.ops)
    assert not graph.node("cache") and graph.node("app_server").replicas == 3 and graph.edges == base.edges and not skipped


@pytest.mark.parametrize("text", ["add a cache", "put radius in front of the database", "use Redis", "एक कैश जोड़ो"])
def test_a_part_they_did_mention_stays(base, text):
    assert drop_unsaid(Interpretation(ops=CACHE, reply=""), text, base).ops == CACHE


@pytest.mark.parametrize("text, expected", [
    ("a primary with a standby", (2, True)),
    ("2 load balancers, and a primary database with a standby", (2, True)),
    ("aur database ka ek standby", (2, True)),
    ("a primary with two standbys", (3, True)),
    ("a primary without a standby", (1, False)),
    ("a standby load balancer", (1, False)),
    ("keep one load balancer on standby", (1, False)),
    ("a standby and two read replicas", (1, False)),
    ("I don't know", (1, False)),
])
def test_a_database_standby_is_heard(base, text, expected):
    assert standby(base, text) == expected


def test_a_standby_can_be_removed(base):
    base.node("database").replicas, base.node("database").standby = 2, True
    assert standby(base, "remove the standby", [Op(op="set_replicas", id="database", replicas=1)]) == (1, False)


def test_a_reply_travelling_back_is_not_reported(base):
    assert apply_ops(base, [Op(op="connect", source="database", target="app_server")]) == (base, [])


def test_the_page_waits_for_every_script_before_it_starts():
    """A quick reply once ran before opening.js had loaded, and the voice stayed off for the whole visit."""
    code = (Path(__file__).parent.parent / "static" / "app.js").read_text()
    assert 'load("/api/status")' in code and 'load("/api/problems")' in code
    assert 'fetch("/api/status")' not in code and 'fetch("/api/problems")' not in code


def test_the_design_is_said_back_with_its_counts(base):
    after = apply_ops(base, [Op(op="set_replicas", id="app_server", replicas=3), Op(op="set_standby", id="database", replicas=2, standby=True)])[0]
    assert say_back(base, after) == ("I understood this. Load Balancer: 1. App Server: 3. Database: 1 primary and 1 standby. "
                                     "Is that right? Say yes, or tell me what to change.")
    assert say_back(base, base).startswith("I didn't hear a change") and say_back(Graph(), Graph()) == ""
    big = Graph(nodes=[Node(id=f"n{i}", type="service", label="x" * 40) for i in range(30)])
    assert len(say_back(base, big)) < MAX_SPOKEN and "in the diagram" in say_back(base, big)
