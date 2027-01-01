"""Short lessons, written by us rather than generated, so they are correct and free to show.

Keep the sentences plain and complete: they are also translated, and clever short ones change meaning.
"""
from .attacks import HOLDS
from .graph import Graph
from .simulate import SimResult

NOT_SAVED = ("The design needs durable storage, which keeps the data even if a server restarts. Every action needs a path to "
             "that data.")
NO_SPARE = ("A component with only one copy is a single point of failure. If it fails, every action that needs it stops. Keep at least two "
            "copies.")
WORK_STOPPED = "The queue still accepts work, but nobody is doing it. Keep at least two workers, so one can carry on."
SPARE_TOO_SMALL = ("When one copy fails, the other copies must handle all the traffic. Keep enough copies for "
                   "that.")
CACHE_LOST = ("The cache answers most requests, so the database gets only a few. If the cache fails, all of "
              "them go to the database. Make sure it can handle that.")
APP_LIMIT = ("Keep the app servers stateless, which means they store no data. Then you can add more app servers behind a load balancer "
             "and handle more traffic.")
DATABASE_LIMIT = ("Read replicas and a cache help with reads only. For more writes, use sharding, batching "
                  "or a queue.")
BOTH_LIMITS = ("The app servers and the database are both past their limit. If you only add app servers, more requests reach "
               "the database. Fix both, and check again.")
BACKLOG = ("The queue keeps requests safe, but the work is done later. Check how much work is waiting in "
           "the queue.")
OTHER_LIMIT = "Every component has a limit. The first one to reach it is the bottleneck. Add more copies of it, or send it less work."
WRONG_ORDER = ("A queue hands out work in order. A campaign puts millions of notifications in it at once, so an urgent one has to wait "
               "behind them. Give urgent notifications their own queue.")
PROVIDER_LOST = ("An outside provider can fail at any time. If nothing keeps the notification, it is lost. Save it, put it in a queue, and "
                 "retry with backoff.")
PROVIDER_SLOW = ("Calls to a failed provider wait until they time out, and use up the capacity that the other channels need. Give each channel its own "
                 "queue and workers.")
NO_PROVIDER = "Push, SMS and email each reach users through an outside provider. Every channel needs a path to one."
CAUSES = {"order": WRONG_ORDER, "lost": PROVIDER_LOST, "slow": PROVIDER_SLOW, "no provider": NO_PROVIDER}
LESSONS = [*CAUSES.values(), NOT_SAVED, NO_SPARE, WORK_STOPPED, SPARE_TOO_SMALL, CACHE_LOST, APP_LIMIT, DATABASE_LIMIT, BOTH_LIMITS, BACKLOG,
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
        if result.cause:
            return CAUSES[result.cause]
        if down and all(kind[i] == "worker" for i in down):
            return WORK_STOPPED
        if any(kind[i] != "cache" for i in down):
            return NO_SPARE
        if down and any(kind[i] == "database" for i in failing):
            return CACHE_LOST
        if any(i in killed for i in failing):
            return SPARE_TOO_SMALL
        if {"service", "database"} <= {kind[i] for i in failing}:
            return BOTH_LIMITS
        if failing:
            worst = max(failing, key=lambda i: result.nodes[i].load / result.nodes[i].capacity)
            return {"service": APP_LIMIT, "database": DATABASE_LIMIT}.get(kind[worst], OTHER_LIMIT)
    return BACKLOG if behind_queue else ""
