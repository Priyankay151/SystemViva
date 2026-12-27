from app.graph import Graph, Op, apply_ops
from app.interpreter import Interpretation, plain_names


def model_said(*names):
    ops = [Op(op="add_node", id=label.lower(), type=kind, label=label) for kind, label in names]
    ops += [Op(op="connect", source=a.id, target=b.id) for a, b in zip(ops, ops[1:])]
    return Interpretation(ops=ops, reply="What happens to MySQL if Nginx stops?")


NAMES = [("load_balancer", "Nginx"), ("service", "App"), ("database", "MySQL")]


def test_names_the_learner_never_said_are_replaced():
    result = plain_names(model_said(*NAMES), "Users load balancer पर जाते हैं, फिर app, फिर database", Graph())
    graph, skipped = apply_ops(Graph(), result.ops)
    assert skipped == [] and [n.label for n in graph.nodes] == ["Load Balancer", "App", "Database"]
    assert [(e.source, e.target) for e in graph.edges] == [("load_balancer", "app"), ("app", "database")]
    assert result.reply == "What happens to database if load balancer stops?"


def test_names_the_learner_said_are_kept():
    said = model_said(*NAMES)
    assert plain_names(said, "Nginx is the load balancer, then the app, then a MySQL database", Graph()) == said
    # Written in another script we can't tell, so the model's name stays.
    assert plain_names(said, "एनजिनएक्स, ऐप, मायएसक्यूएल", Graph()) == said


def test_an_existing_part_is_never_renamed_over():
    graph = apply_ops(Graph(), [Op(op="add_node", id="database", type="database", label="Database")])[0]
    said = model_said(("database", "MySQL"))
    assert plain_names(said, "add another database", graph) == said
