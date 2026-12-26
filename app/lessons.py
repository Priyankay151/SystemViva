"""Short lessons, written by us rather than generated, so they are correct and free to show."""
from .attacks import HOLDS
from .graph import Graph
from .simulate import SimResult

NO_SPARE = "One copy means one failure stops everything. Run at least two."
SPARE_TOO_SMALL = "A spare only helps if the copies left can carry all the traffic. Plan for one being gone."
CACHE_LOST = "A cache hides load. Plan for what the database faces without it."
APP_LIMIT = "Stateless servers scale by adding copies behind a load balancer."
DATABASE_LIMIT = "Read copies help reads. Writes need sharding, batching or a queue."
BACKLOG = "The queue protects users, but work is delayed. Watch the backlog."
OTHER_LIMIT = "Every part has a limit. Add copies of the busiest part, or send it less work."
LESSONS = [NO_SPARE, SPARE_TOO_SMALL, CACHE_LOST, APP_LIMIT, DATABASE_LIMIT, BACKLOG, OTHER_LIMIT]


def lesson_for(graph: Graph, result: SimResult, killed: list[str]) -> str:
    """The idea behind the main failure, or "" if there is nothing to teach."""
    kind = {n.id: n.type for n in graph.nodes}
    down = [i for i, node in result.nodes.items() if node.status == "down"]
    overloaded = [i for i, node in result.nodes.items() if node.status == "overloaded"]
    # Parts fed only by queues fall behind without failing anyone.
    callers = {i: [e.source for e in graph.edges if e.target == i] for i in kind}
    behind_queue = [i for i in overloaded if callers[i] and all(kind[c] == "queue" for c in callers[i])]
    failing = [i for i in overloaded if i not in behind_queue]

    if result.success_rate < HOLDS:
        if any(kind[i] != "cache" for i in down):
            return NO_SPARE
        if down and any(kind[i] == "database" for i in failing):
            return CACHE_LOST
        if any(i in killed for i in failing):
            return SPARE_TOO_SMALL
        if failing:
            worst = max(failing, key=lambda i: result.nodes[i].load / result.nodes[i].capacity)
            return {"service": APP_LIMIT, "database": DATABASE_LIMIT}.get(kind[worst], OTHER_LIMIT)
    return BACKLOG if behind_queue else ""
