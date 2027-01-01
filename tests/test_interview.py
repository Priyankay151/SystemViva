"""The ranked points and attacks for Interview mode, for every problem that has them."""
import copy
import json
import re

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import interview, packs
from app.attacks import HOLDS
from app.main import app
from app.graph import Edge, Graph, Node
from app.interview import Interview, points_for, question, values, words
from app.problems import PROBLEMS
from app.simulate import simulate

def _feed() -> Graph:
    parts = {"users": ("client", 1, 1), "lb": ("load_balancer", 2, 1), "app": ("service", 3, 1), "queue": ("queue", 2, 1), "worker": ("worker", 2, 1),
             "feeds": ("cache", 2, 1), "db": ("database", 2, 5)}
    arrows = ["users lb", "lb app", "app db", "app feeds", "app queue", "queue worker", "worker feeds", "worker db"]
    return Graph(nodes=[Node(id=i, type=t, label=i, replicas=r, shards=s) for i, (t, r, s) in parts.items()],
                 edges=[Edge(source=a, target=b) for a, b in (x.split() for x in arrows)])


WITHOUT_STEPS = {"twitter": _feed()}  # our design, for a problem with no guided steps yet
IDS = sorted(p.parent.name for p in packs.CONTENT.glob("*/interview.json"))


@pytest.fixture(params=IDS)
def built(request):
    return interview.interview(request.param)


def raw():
    return json.loads((packs.CONTENT / "url-shortener" / "interview.json").read_text())


def test_there_is_an_interview_to_check():
    assert "url-shortener" in IDS


def test_the_most_critical_points_come_first(built):
    for level in ("beginner", "experienced"):
        order = [p.priority for p in points_for(built, level)]
        assert order == sorted(order, key=["must", "should", "extra"].index) and order[0] == "must"


def test_every_step_can_be_practised(built):
    """Each of the ten steps has a point at both levels, or the scorecard could never send anyone back to it."""
    for level in ("beginner", "experienced"):
        assert {p.step for p in points_for(built, level)} == set(interview.steps())


def test_beginners_are_not_asked_for_what_only_experienced_learners_are_taught(built):
    points = points_for(built, "beginner")
    assert points and all(not p.experienced and p.needs and not any(n.experienced for n in p.needs) for p in points)
    assert len(points) < len(points_for(built, "experienced"))


def test_no_text_is_left_unfilled(built):
    known = values(built)
    for p in built.points:
        w = words(p, known)
        for text in (w["ask"], w["hint"], w["bigger_hint"], w["answer"], *w["also_right"], *w["not_enough"], *(n["text"] for n in w["needs"])):
            assert not re.search(r"\{(?!code\})|[\0\1]", text), text
    for a in built.attacks:
        assert "{" not in question(a, built.id, "Database")


def test_questions_and_hints_fit_any_design(built):
    """They must not assume a component or a number that the learner may not have."""
    for p in built.points:
        for text in (p.ask, p.hint, p.bigger_hint):
            assert not re.search(r"\b(your only|the standby|your standby|your cache|your shards|your replicas?)\b", text), text
    for a in built.attacks:
        assert "your peak" not in a.ask, a.ask


def test_what_the_guided_steps_put_first_is_must_cover():
    assert {"redirect-flow", "unique-codes", "durability", "read-traffic", "availability"} == {p.id for p in interview.interview("url-shortener").points if p.priority == "must"}


def test_each_attack_can_really_break_a_design(built):
    """Our own design with no spares must fail each attack, or asking about it would be pointless."""
    pack, actions = packs.load_pack(built.id), PROBLEMS[built.id].actions
    designs = [pack.designs.reference.graph, *(a.graph for a in pack.designs.alternatives)] if pack.designs else [WITHOUT_STEPS[built.id]]
    for a in built.attacks:
        broken = False
        for graph in designs:
            for n in [n for n in graph.nodes if a.kill is None or n.type == a.kill]:
                bare = graph.model_copy(deep=True)
                if a.kill:
                    bare.node(n.id).replicas = 1
                broken |= simulate(bare, actions, a.times or 1, [n.id] if a.kill else []).success_rate < HOLDS
        assert broken, (a.kill, a.times)


def test_requirements_come_before_components(built):
    """The owner's rule: an interview never opens by asking for a design."""
    first, second = interview.prompts(built)[:2]
    for text in (first["ask"], first["placeholder"], first["hint"], first["bigger_hint"], second["ask"], second["placeholder"]):
        assert not re.search(r"load balancer|server|cache|database|queue|shard", text, re.I), text


def test_the_opening_is_filled_in_and_asks_our_approved_questions(built):
    for o in interview.prompts(built):
        assert all(o[k] and "{" not in o[k] for k in ("ask", "placeholder", "hint", "bigger_hint", "answer")) and len(o["ask"]) <= 300
    assert "2,000 QPS" in interview.prompts(built)[3]["ask"] and len(interview.clarifying(built)) >= 3


@pytest.mark.parametrize("change, message", [
    (lambda d: d["opening"].reverse(), "Open in this order"),
    (lambda d: d["opening"][1].update(help_from="made-up"), "No point called"),
    (lambda d: d["opening"][0].update(hint=None), "write a hint"),
    (lambda d: d["points"].reverse(), "in order"),
    (lambda d: [p.update(priority="should") for p in d["points"] if p["priority"] == "must"], "must-cover"),
    (lambda d: d["points"].append(copy.deepcopy(d["points"][-1])), "same id"),
    (lambda d: d["points"][0].update(step="Drawing"), "Not a step"),
    (lambda d: d["points"][0].update(answer="About {made_up} QPS."), "never worked out"),
    (lambda d: d["flows"].pop(), "Rank each action"),
    (lambda d: d["attacks"].append(d["attacks"][0]), "listed twice"),
    (lambda d: d["attacks"][0].update(kill=None), "must remove"),
])
def test_mistakes_are_caught(change, message):
    data = raw()
    change(data)
    with pytest.raises(ValidationError, match=message):
        Interview.model_validate(data)


def test_a_change_needs_approval_again(built):
    changed = built.model_copy(deep=True)
    changed.points[0].ask += " Why?"
    assert interview.fingerprint(changed) != interview.fingerprint(built)


def test_the_review_page_is_up_to_date(built):
    assert (packs.CONTENT / built.id / "REVIEW-INTERVIEW.md").read_text() == interview.review(built)


def test_the_scorecard_lists_each_point_with_its_step(monkeypatch):
    monkeypatch.setattr(interview, "approved", lambda _: True)
    points = TestClient(app).get("/api/interview/url-shortener/points?level=beginner").json()
    by = {p["id"]: p for p in points}
    assert [p["priority"] for p in points[:5]] == ["must"] * 5 and by["redirect-flow"]["number"] == 6
    assert by["unique-codes"]["step"] == "Data model"  # step 7 teaches it to experienced learners only
    monkeypatch.delenv("GUIDE_PREVIEW", raising=False)
    monkeypatch.setattr(interview, "approved", lambda built: built.id != "twitter")
    assert TestClient(app).get("/api/interview/twitter/points").status_code == 404


def test_every_skill_links_to_a_real_step():
    from app import scorecard
    assert set(scorecard.PRACTISE) == set(scorecard.SKILLS) and set(scorecard.PRACTISE.values()) <= set(interview.steps())


def test_our_design_holds_on_an_ordinary_day_and_survives_any_one_failure():
    graph, actions = WITHOUT_STEPS["twitter"], PROBLEMS["twitter"].actions
    for killed in ([], *([n.id] for n in graph.nodes if n.type != "client")):
        assert simulate(graph, actions, 1, killed).success_rate == 1, killed


def test_a_feed_design_listed_by_its_components_can_read_its_feeds():
    from app import interpreter
    from app.graph import apply_ops
    graph, _ = apply_ops(Graph(), interpreter.offline("Clients, 2 load balancers, 3 app servers, 2 queues, 2 workers, 2 redis caches and 5 database shards", Graph()).ops)
    database = next(n for n in graph.nodes if n.type == "database")
    assert (database.shards, database.replicas) == (5, 1)
    assert simulate(graph, PROBLEMS["twitter"].actions).success_rate == 1
