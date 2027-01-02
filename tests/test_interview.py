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
from app.problems import ALL, PROBLEMS
from app.simulate import simulate

def _feed() -> Graph:
    parts = {"users": ("client", 1, 1), "lb": ("load_balancer", 2, 1), "app": ("service", 3, 1), "queue": ("queue", 2, 1), "worker": ("worker", 2, 1),
             "feeds": ("cache", 2, 1), "db": ("database", 2, 5)}
    arrows = ["users lb", "lb app", "app db", "app feeds", "app queue", "queue worker", "worker feeds", "worker db"]
    return Graph(nodes=[Node(id=i, type=t, label=i, replicas=r, shards=s) for i, (t, r, s) in parts.items()],
                 edges=[Edge(source=a, target=b) for a, b in (x.split() for x in arrows)])


def _notify() -> Graph:
    """An urgent queue and workers for each channel, and one more for campaigns."""
    parts = {"users": ("client", 1, 1), "lb": ("load_balancer", 2, 1), "app": ("service", 2, 1), "db": ("database", 2, 6)}
    arrows = ["users lb", "lb app", "app db"]
    for name, workers in (("urgent push", 3), ("urgent sms", 2), ("urgent email", 2), ("campaign push", 18)):
        queue, worker, provider = f"{name} queue", f"{name} worker", f"{name.split()[1]} provider"
        parts |= {queue: ("queue", 2, 1), worker: ("worker", workers, 1), provider: ("service", 1, 1)}
        arrows += [("app", queue), (queue, worker), (worker, "db"), (worker, provider)]
    arrows = [a.split() if isinstance(a, str) else a for a in arrows]
    return Graph(nodes=[Node(id=i, type=t, label=i, replicas=r, shards=s) for i, (t, r, s) in parts.items()], edges=[Edge(source=a, target=b) for a, b in arrows])


WITHOUT_STEPS = {"twitter": _feed(), "notification-service": _notify()}  # our design, for a problem with no guided steps yet
WEAK = {"notification-service": [Graph(  # the app server calls each provider itself. Our own design survives a failed provider, as it should
    nodes=[Node(id="users", type="client", label="users"), Node(id="app", type="service", label="app", replicas=9), Node(id="db", type="database", label="db", replicas=2, shards=6),
           *(Node(id=f"{c} provider", type="service", label=f"{c} provider") for c in ("push", "sms", "email"))],
    edges=[Edge(source="users", target="app"), *(Edge(source="app", target=t) for t in ("db", "push provider", "sms provider", "email provider"))])]}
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
    pack, actions = packs.load_pack(built.id), ALL[built.id].actions
    designs = [pack.designs.reference.graph, *(a.graph for a in pack.designs.alternatives)] if pack.designs else [WITHOUT_STEPS[built.id], *WEAK.get(built.id, [])]
    for a in built.attacks:
        broken = False
        for graph in designs:
            for n in [n for n in graph.nodes if a.kill is None or n.type == a.kill or a.kill == "provider" and "provider" in n.id]:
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


@pytest.mark.parametrize("problem", WITHOUT_STEPS)
def test_our_design_holds_on_an_ordinary_day_and_survives_any_one_failure(problem):
    graph, actions = WITHOUT_STEPS[problem], ALL[problem].actions
    for killed in ([], *([n.id] for n in graph.nodes if n.type != "client")):
        assert simulate(graph, actions, 1, killed).success_rate == 1, killed


def test_a_feed_design_listed_by_its_components_can_read_its_feeds():
    from app import interpreter
    from app.graph import apply_ops
    graph, _ = apply_ops(Graph(), interpreter.offline("Clients, 2 load balancers, 3 app servers, 2 queues, 2 workers, 2 redis caches and 5 database shards", Graph()).ops)
    database = next(n for n in graph.nodes if n.type == "database")
    assert (database.shards, database.replicas) == (5, 1)
    assert simulate(graph, PROBLEMS["twitter"].actions).success_rate == 1


def test_a_provider_is_attacked_as_another_company_and_not_as_a_server():
    built = interview.interview("notification-service")
    found = interview.attacks_for(built, _notify())
    asked = [a for a in found if "provider" in a.id]
    assert found[0].id == "kill:push provider" and [a.id for a in found[-2:]] == ["kill:sms provider", "kill:email provider"]  # the others would repeat the lesson
    assert len(asked) == 3 and all("stopped answering" in a.question for a in asked)
    assert [a.id for a in found if "app" in a.id] == ["kill:app"] and len({a.id for a in found}) == len(found)
    assert any("19,000 notifications a second" in a.question for a in found)


def test_a_second_push_provider_is_a_way_to_handle_twice_the_traffic():
    """More workers alone don't help, because one provider has a rate limit."""
    def rate(spare):
        graph = _notify()
        for n in graph.nodes:
            n.replicas = 1 if "provider" in n.id else n.replicas * 2
            n.shards *= 2 if n.type == "database" else 1
        if spare:
            graph.nodes.append(Node(id="backup push provider", type="service", label="Backup push provider"))
            graph.edges += [Edge(source=f"{kind} push worker", target="backup push provider") for kind in ("urgent", "campaign")]
        return simulate(graph, ALL["notification-service"].actions, 2).success_rate
    assert rate(False) < HOLDS and rate(True) == 1


def test_a_problem_being_written_is_only_in_the_private_preview(monkeypatch):
    client, body = TestClient(app), {"graph": {}, "problem": "notification-service"}
    monkeypatch.delenv("GUIDE_PREVIEW", raising=False)
    assert client.post("/api/attack", json=body).status_code == 422
    assert client.get("/api/interview/notification-service").status_code == 404
    monkeypatch.setenv("GUIDE_PREVIEW", "1")
    assert client.post("/api/attack", json=body).status_code == 200
    assert "notification-service" in [p["id"] for p in client.get("/api/problems").json()]


def test_only_the_model_is_told_how_to_draw_providers(monkeypatch):
    monkeypatch.setenv("GUIDE_PREVIEW", "1")
    listed = {p["id"]: p for p in TestClient(app).get("/api/problems").json()}
    assert "drawing" not in listed["notification-service"] and ALL["notification-service"].drawing
    assert not any(p.drawing for p in PROBLEMS.values())  # the other problems are sent exactly what they were
