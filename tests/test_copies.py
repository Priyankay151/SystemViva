import pytest

from app.graph import Graph, Op, apply_ops
from app.interpreter import Interpretation, merge_copies, offline, problem_with

BASE = apply_ops(Graph(), offline("clients, load balancer, 2 app servers, redis, database", Graph()).ops)[0]


def after(ops, graph=BASE):
    result, skipped = apply_ops(graph, merge_copies(Interpretation(ops=ops), graph).ops)
    assert skipped == []
    return {n.id: n.replicas for n in result.nodes}, {(e.source, e.target) for e in result.edges}


EDGES = {(e.source, e.target) for e in BASE.edges}
PARTS = {n.id: n.replicas for n in BASE.nodes}
SECOND = [Op(op="add_node", id="load_balancer_2", type="load_balancer", label="Load Balancer 2"),
          Op(op="connect", source="client", target="load_balancer_2"),
          Op(op="connect", source="load_balancer_2", target="app_server")]


@pytest.mark.parametrize("ops", [SECOND, *([Op(op="set_replicas", id="load_balancer", replicas=n), *SECOND] for n in (1, 2))])
def test_a_second_load_balancer_is_a_copy(ops):
    assert after(ops) == ({**PARTS, "load_balancer": 2}, EDGES)


def test_a_backup_of_a_part_with_another_name():
    ops = [Op(op="add_node", id="backup_cache", type="cache", label="Backup Cache"),
           Op(op="connect", source="redis_cache", target="backup_cache")]
    assert after(ops) == ({**PARTS, "redis_cache": 2}, EDGES)


def test_numbered_parts_in_a_new_design_become_one():
    ops = [Op(op="add_node", id=f"app_server_{i}", type="service", label=f"App Server {i}") for i in (1, 2, 3)]
    assert after(ops, Graph())[0] == {"app_server_1": 3}


@pytest.mark.parametrize("op", [
    Op(op="add_node", id="user_database", type="database", label="User Database"),
    Op(op="add_node", id="s3", type="storage", label="S3"),
    Op(op="add_node", id="cdn", type="cdn", label="CDN")])
def test_really_different_parts_stay_separate(op):
    assert after([op])[0] == {**PARTS, op.id: 1}


def test_a_replacement_is_not_a_copy():
    ops = [Op(op="remove_node", id="database"), Op(op="add_node", id="database_2", type="database", label="Database 2")]
    assert after(ops)[0]["database_2"] == 1


def test_a_change_that_changes_nothing_is_asked_again():
    same = Interpretation(ops=[Op(op="set_replicas", id="load_balancer", replicas=1)])
    assert "exactly as it was" in problem_with(same, BASE)
    assert problem_with(Interpretation(ops=[]), BASE) == ""
