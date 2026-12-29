"""Picks the attack that hurts a design most. The simulator decides, so this uses no AI and no credits."""
from pydantic import BaseModel, Field

from .graph import Graph
from .simulate import Action, rough, simulate

HOLDS = 0.99  # a design survives an attack if at least this share of requests succeed


class Attack(BaseModel):
    id: str
    question: str
    traffic: float = 1
    killed: list[str] = Field(default_factory=list)


def _surge(times: int, normal_rps: int, opening: str = "") -> Attack:
    return Attack(id=f"traffic:{times}", traffic=times, question=(
        f"{opening}Suppose traffic grows to {times} times the normal peak, about {rough(normal_rps * times)} QPS. "
        "Which component reaches its limit first, and why?"))


def next_attack(graph: Graph, actions: list[Action], used: list[str]) -> Attack | None:
    """The unused attack with the lowest success rate, or None if nothing worth asking is left."""
    def success(attack: Attack) -> float:
        return simulate(graph, actions, attack.traffic, attack.killed).success_rate

    normal_rps = round(sum(a.rps for a in actions))
    ordinary_day = simulate(graph, actions)

    # A design that fails on an ordinary day has to face that before anything else.
    ordinary = Attack(id="traffic:1", question=(
        f"Nothing has gone wrong yet. It's the peak of a normal day, about {rough(normal_rps)} QPS. "
        "Does your design cope, and why?"))
    if ordinary_day.unsaved:
        ordinary.question = ("Nothing has gone wrong yet. Someone saved something yesterday and wants it "
                             "today. How does your design find it?")
    if ordinary.id not in used and ordinary_day.success_rate < HOLDS:
        return ordinary

    options = [Attack(id=f"kill:{n.id}", killed=[n.id],
                      question=f"One copy of your {n.label} just failed. What do users see, and why?")
               for n in graph.nodes if n.type != "client"]
    options += [_surge(10, normal_rps), _surge(3, normal_rps)]
    scored = [(success(a), a) for a in options if a.id not in used]
    rate, worst = min(scored, key=lambda pair: pair[0], default=(1, None))
    if worst and rate < HOLDS:
        return worst
    last = _surge(50, normal_rps, "Nice work: nothing I have left would hurt this design. Let's go further. ")
    return None if last.id in used else last
