"""Picks the next attack. The simulator proves what breaks, so this uses no AI and no credits.

A problem with an approved list is attacked in that order, most critical flow first. Any other problem gets the attack
that hurts the design most.
"""
from pydantic import BaseModel, Field

from .delivery import providers
from .graph import Graph
from .simulate import Action, rough, simulate

HOLDS = 0.99  # a design survives an attack if at least this share of requests succeed


class Attack(BaseModel):
    id: str
    question: str
    traffic: float = 1
    killed: list[str] = Field(default_factory=list)


def unit(actions: list[Action]) -> str:
    return "notifications a second" if any(a.channels for a in actions) else "QPS"


def _surge(times: int, normal_rps: int, opening: str = "", unit: str = "QPS") -> Attack:
    return Attack(id=f"traffic:{times}", traffic=times, question=(
        f"{opening}Suppose traffic grows to {times} times the normal peak, about {rough(normal_rps * times)} {unit}. "
        "Which component reaches its limit first, and why?"))


def _last(normal_rps: int, used: list[str], held: bool, unit: str) -> Attack | None:
    praise = "Nice work: nothing I have left would hurt this design. " if held else ""
    last = _surge(50, normal_rps, f"{praise}Let's go further. ", unit)
    return None if last.id in used else last


def next_attack(graph: Graph, actions: list[Action], used: list[str], ranked: list[Attack] | None = None,
                flows: list[str] | None = None) -> Attack | None:
    """The most important unused attack that breaks the design, or None if nothing worth asking is left.

    `ranked` and `flows` (names of actions) are the owner's order, most critical first."""
    def success(attack: Attack) -> float:
        return simulate(graph, actions, attack.traffic, attack.killed).success_rate

    normal_rps = round(sum(a.rps for a in actions))
    ordinary_day = simulate(graph, actions)

    # A design that fails on an ordinary day has to face that before anything else.
    ordinary = Attack(id="traffic:1", question=(
        f"Nothing has gone wrong yet. It's the peak of a normal day{', and a campaign is running' if any(a.bulk for a in actions) else ''}: about {rough(normal_rps)} {unit(actions)}. "
        "Does your design cope, and why?"))
    if ordinary_day.unsaved:
        ordinary.question = ("Nothing has gone wrong yet. Someone saved something yesterday and wants it "
                             "today. How does your design find it?")
        if any(a.channels for a in actions):
            ordinary.question = ("Nothing has gone wrong yet. A team asks what happened to a notification that they sent yesterday. "
                                 "How does your design find the answer?")
    if ordinary.id not in used and ordinary_day.success_rate < HOLDS:
        return ordinary

    if ranked is not None:
        order = flows or []
        breaking = []
        for place, a in enumerate(ranked):
            if not a.killed and ordinary_day.success_rate < HOLDS:
                continue  # it is over its limit today, so more traffic teaches nothing new
            before = {x.name: x.rate for x in simulate(graph, actions, a.traffic).actions} if a.killed else {}
            # In a flow that was failing anyway, losing the component must do most of the damage to be the lesson.
            broken = [order.index(x.name) if x.name in order else len(order) for x in simulate(graph, actions, a.traffic, a.killed).actions
                      if x.rate < HOLDS and (before.get(x.name, 1) >= HOLDS or x.rate < before[x.name] / 2)]
            if broken:
                breaking.append((min(broken), place, a))
        left = [b for b in breaking if b[2].id not in used]
        if left:
            return min(left, key=lambda b: b[:2])[2]
        if breaking or ordinary_day.success_rate < HOLDS:
            return None
        return _last(normal_rps, used, held=True, unit=unit(actions))  # 50 times the traffic is for a design that held

    outside = providers(graph) if any(a.channels for a in actions) else set()
    options = [Attack(id=f"kill:{n.id}", killed=[n.id], question=(
                   f"The {n.label} just stopped answering, and we can't fix it. What happens to the notifications, and why?"
                   if n.id in outside else f"One copy of your {n.label} just failed. What do users see, and why?"))
               for n in graph.nodes if n.type != "client"]
    options += [_surge(10, normal_rps, unit=unit(actions)), _surge(3, normal_rps, unit=unit(actions))]
    scored = [(success(a), a) for a in options if a.id not in used]
    rate, worst = min(scored, key=lambda pair: pair[0], default=(1, None))
    if worst and rate < HOLDS:
        return worst
    return _last(normal_rps, used, held=all(rate >= HOLDS for rate in (success(a) for a in options)), unit=unit(actions))
