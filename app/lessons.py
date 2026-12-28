"""Short lessons, written by us rather than generated, so they are correct and free to show.

Keep the sentences plain and complete: they are also translated, and clever short ones change meaning.
"""
from .attacks import HOLDS
from .graph import Graph
from .simulate import SimResult

NOT_SAVED = ("Something in the design must keep the data safely, even if a server restarts. Every action needs a path to "
             "that data.")
NO_SPARE = ("If a part has only one copy and it fails, every action that needs it stops. Keep at least two "
            "copies.")
WORK_STOPPED = "The queue still accepts work, but nobody is doing it. Keep at least two workers, so one can carry on."
SPARE_TOO_SMALL = ("When one copy fails, the other copies must handle all the traffic. Keep enough copies for "
                   "that.")
CACHE_LOST = ("The cache answers most requests, so the database gets only a few. If the cache fails, all of "
              "them go to the database. Make sure it can handle that.")
APP_LIMIT = ("Do not store data on the app servers. Then you can add more app servers behind a load balancer "
             "and handle more traffic.")
DATABASE_LIMIT = ("Extra copies of the database help with reading data. For writing data, use sharding, batching "
                  "or a queue.")
BACKLOG = ("The queue keeps requests safe, but the work is done later. Check how much work is waiting in "
           "the queue.")
OTHER_LIMIT = "Every part has a limit. Add more copies of the busiest part, or send it less work."
LESSONS = [NOT_SAVED, NO_SPARE, WORK_STOPPED, SPARE_TOO_SMALL, CACHE_LOST, APP_LIMIT, DATABASE_LIMIT, BACKLOG,
           OTHER_LIMIT]


def lesson_for(graph: Graph, result: SimResult, killed: list[str]) -> str:
    """The idea behind the main failure, or "" if there is nothing to teach."""
    kind = {n.id: n.type for n in graph.nodes}
    down = [i for i, node in result.nodes.items() if node.status == "down" and i not in result.extras]
    overloaded = [i for i, node in result.nodes.items() if node.status == "overloaded" and i not in result.extras]
    # Parts fed only by queues fall behind without failing anyone.
    callers = {i: [e.source for e in graph.edges if e.target == i] for i in kind}
    behind_queue = [i for i in overloaded if callers[i] and all(kind[c] == "queue" for c in callers[i])]
    failing = [i for i in overloaded if i not in behind_queue]

    if result.unsaved:
        return NOT_SAVED
    if result.success_rate < HOLDS:
        if down and all(kind[i] == "worker" for i in down):
            return WORK_STOPPED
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
