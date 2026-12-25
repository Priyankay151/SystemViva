"""A deliberately simple load model. The numbers teach trade-offs; they are not benchmarks.

- A load balancer or client splits traffic across its healthy targets.
- Any other part calls every target it points to.
- A healthy cache answers CACHE_HIT of the reads, so databases beside or behind it see the rest.
- A queue accepts work and lets the parts behind it run at their own pace.
- Killing a part removes ONE replica, so redundancy matters.
"""
from pydantic import BaseModel, Field

from .graph import Graph

CACHE_HIT = 0.8
# Requests per second that one replica can handle.
CAPACITY = {"client": float("inf"), "cdn": 100_000, "load_balancer": 50_000, "service": 1_000,
            "cache": 50_000, "database": 1_000, "queue": 50_000, "worker": 500, "storage": 5_000}


class NodeResult(BaseModel):
    load: float
    capacity: float | None  # None means unlimited
    status: str  # ok, hot, overloaded, down, idle


class SimResult(BaseModel):
    success_rate: float
    nodes: dict[str, NodeResult]
    events: list[str] = Field(default_factory=list)


def topological(graph: Graph) -> list[str]:
    incoming = {n.id: 0 for n in graph.nodes}
    for e in graph.edges:
        incoming[e.target] += 1
    ready = [i for i, count in incoming.items() if count == 0]
    order: list[str] = []
    while ready:
        current = ready.pop(0)
        order.append(current)
        for target in graph.targets(current):
            incoming[target] -= 1
            if incoming[target] == 0:
                ready.append(target)
    if len(order) != len(graph.nodes):
        raise ValueError("The diagram contains a loop.")
    return order


def simulate(graph: Graph, base_rps: float = 500, traffic: float = 1, killed: list[str] | None = None) -> SimResult:
    if not graph.nodes:
        return SimResult(success_rate=0, nodes={}, events=["The diagram is empty."])
    killed = killed or []
    ids = {n.id for n in graph.nodes}
    if any(e.source not in ids or e.target not in ids for e in graph.edges):
        raise ValueError("The diagram has a connection to a missing part.")
    order = topological(graph)
    kind = {n.id: n.type for n in graph.nodes}
    label = {n.id: n.label for n in graph.nodes}
    capacity = {n.id: CAPACITY[n.type] * max(n.replicas - (n.id in killed), 0) if n.type != "client"
                else float("inf") for n in graph.nodes}
    load = {i: 0.0 for i in order}
    clients = [i for i in order if kind[i] == "client"]
    entries = clients or [i for i in order if not any(e.target == i for e in graph.edges)]
    for i in entries:
        load[i] = base_rps * traffic / len(entries)

    def splits(i: str) -> bool:
        return kind[i] in ("client", "load_balancer")

    def live(i: str) -> list[str]:
        return [t for t in graph.targets(i) if capacity[t] > 0]

    for i in order:
        # A dead cache is bypassed, so its traffic carries on to whatever is behind it.
        passed = load[i] if kind[i] == "cache" else min(load[i], capacity[i])
        targets = graph.targets(i)
        if not targets or passed == 0:
            continue
        if splits(i):
            for t in live(i):
                load[t] += passed / len(live(i))
            continue
        if kind[i] in ("cache", "cdn") and capacity[i] > 0:
            passed *= 1 - CACHE_HIT
        beside_cache = any(kind[t] == "cache" and 0 < load[i] <= capacity[t] for t in targets)
        for t in targets:
            load[t] += passed * (1 - CACHE_HIT) if beside_cache and kind[t] == "database" else passed

    success: dict[str, float] = {}
    for i in reversed(order):
        own = 1.0 if load[i] <= capacity[i] else capacity[i] / load[i]
        targets = graph.targets(i)
        if splits(i) and targets:
            alive = live(i)
            own *= sum(success[t] for t in alive) / len(alive) if alive else 0
        elif kind[i] == "cache":
            behind = 1.0
            for t in targets:
                behind *= success[t]
            own = CACHE_HIT * own + (1 - CACHE_HIT) * behind if capacity[i] > 0 else behind
        elif kind[i] != "queue":
            for t in targets:
                own *= success[t]
        success[i] = own

    results, events = {}, []
    for i in order:
        cap = capacity[i]
        if cap == 0:
            status = "down"
            events.append(f"{label[i]} is down: it had no spare replica.")
        elif load[i] > cap:
            status = "overloaded"
            events.append(f"{label[i]} is overloaded: {load[i]:,.0f} requests/s against a limit of {cap:,.0f}.")
        elif load[i] == 0:
            status = "idle"
        else:
            status = "hot" if load[i] > 0.7 * cap else "ok"
        if i in killed and cap > 0:
            events.append(f"{label[i]} lost a replica and kept running.")
        results[i] = NodeResult(load=round(load[i], 1), capacity=None if cap == float("inf") else cap, status=status)
    rate = sum(success[i] for i in entries) / len(entries)
    return SimResult(success_rate=round(rate, 4), nodes=results, events=events or ["Everything held up."])
