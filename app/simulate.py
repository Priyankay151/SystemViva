"""A deliberately simple load model. The numbers teach trade-offs; they are not benchmarks.

It follows each thing users do, such as "Create a short URL", from the user to where the data is kept.

- A load balancer or client sends each request to one healthy target. Any other part calls every part it needs.
- Reads and writes are separate. Copies of a database share its reads, but every copy must store every write.
  Shards split both.
- A healthy cache answers CACHE_HIT of the reads. It never helps a write, and it is not a safe place to keep data.
- In a feed app, workers that fill a cache prepare every follower's feed when someone posts (fan-out on write), so one
  post is many cache writes. Without them, each feed is built from the database when it is opened, which costs many
  queries (fan-out on read), and a cache in front of it gets one lookup for each of them. If those workers are overloaded, feeds fall further and further behind, so that counts.
- With several cache servers, each prepared feed is kept on two of them, so losing one loses no feeds. Every feed update
  is then written twice.
- Photos and other files kept beside a database are shown, but their traffic isn't counted.
- A queue accepts writes. The work behind it can be late, but it must not stop.
- An action works only if it has a path to the data.
- Killing a part removes ONE copy, so spare copies matter.

The diagram doesn't say what each part is for, so some of it is worked out from the names. Whatever is assumed is
listed in `notes`, so the learner can see it.
"""
import re
from functools import cache

from pydantic import BaseModel, Field

from .graph import Graph, Node

CACHE_HIT = 0.8
JOB = 100  # feeds that a worker updates in one job
# Requests per second that one copy can handle. Chosen for teaching: real limits depend on the machine and the work.
CAPACITY = {"client": float("inf"), "cdn": 100_000, "load_balancer": 50_000, "service": 2_000,
            "cache": 50_000, "database": 5_000, "queue": 50_000, "worker": 500, "storage": 5_000}
KEEPS_DATA = ("database", "storage")
READS = re.compile(r"read|reads|reader|readers|redirect|redirects|redirector|feed|feeds|timeline|replica|replicas")
WRITES = re.compile(r"write|writes|writer|writers|create|creates|creator|creation|shorten|post|tweet|publish|primary|"
                    r"master|leader")
MAKES_IDS = re.compile(r"generator|generation|generate|kgs|snowflake")
EXTRA = re.compile(r"analytics|metrics|statistics|stats|logs|logging|logger|monitoring|tracking|audit|notification|"
                   r"notifications|notifier|email|emails|media|image|images|photo|photos")
QUEUED = "Finish the queued work"


class Action(BaseModel):
    """Something users do."""
    name: str
    rps: float = Field(gt=0)  # requests per second on an ordinary day
    writes: bool = False
    shared: bool = False  # everyone gets the same answer, so a CDN can keep it
    reaches: int = Field(default=0, ge=0)  # feeds that one post must appear in
    builds: int = Field(default=1, ge=1)  # database queries that one read costs if nothing was prepared ahead
    channels: dict[str, float] = Field(default_factory=dict)  # sent through outside providers: the share on each channel. See delivery.py
    bulk: bool = False  # one request that becomes many notifications, such as a campaign


class ActionResult(BaseModel):
    name: str
    rate: float  # the share that succeeds


class NodeResult(BaseModel):
    load: float
    capacity: float | None  # None means unlimited
    status: str  # ok, hot, overloaded, down, idle
    outside: bool = False  # another company runs it, such as an SMS provider


class SimResult(BaseModel):
    success_rate: float  # of the action that does worst, so a rare one can't fail unnoticed
    actions: list[ActionResult] = Field(default_factory=list)
    nodes: dict[str, NodeResult]
    events: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)  # what was assumed about this design
    extras: list[str] = Field(default_factory=list)  # parts users can do without
    unsaved: bool = False  # an action has no path to the data
    cause: str = ""  # from delivery.py: why notifications fail, if it isn't an ordinary overload or a missing copy

    def outcome(self) -> str:
        return " ".join(f"{a.name}: {a.rate:.0%} succeed." for a in self.actions)


def rough(amount: float) -> str:
    """Two figures are enough: these limits are for teaching."""
    return f"{float(f'{amount:.2g}'):,.0f}"


def database_share(node: Node, left: int, reads: float, writes: float) -> tuple[float, float]:
    """The share of its queries that a database can handle with `left` copies in one shard, and its limit in QPS."""
    each, total = CAPACITY["database"], reads + writes
    writes, reads = writes / node.shards, total / node.shards - writes / node.shards

    def work(copies: int) -> float:
        """What each copy has to do. A standby only waits to take over, so it answers no reads."""
        return writes + reads / (1 if node.standby else copies)

    def share(copies: int) -> float:
        return 0 if copies == 0 else min(1, each / work(copies)) if work(copies) else 1

    served = (share(node.replicas) * (node.shards - 1) + share(left)) / node.shards
    if left <= 0 and node.shards == 1:
        return served, 0
    busiest = work(max(left, 1))
    return served, each * total / busiest if busiest else each * left * node.shards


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


class _Design:
    """Works out, before anything breaks, which parts each action uses."""

    def __init__(self, graph: Graph):
        self.graph = graph
        self.part = {n.id: n for n in graph.nodes}
        self.kind = {n.id: n.type for n in graph.nodes}
        self.words = {n.id: set(re.findall(r"[a-z]+", f"{n.label} {n.id}".lower().replace("_", " ")))
                      for n in graph.nodes}
        # Remembered for this one design only.
        self.extras, self._saves = cache(self._extras), cache(self._path)
        self.fed = {e.target for e in graph.edges if self.kind[e.source] == "worker"}

    def named(self, i: str, pattern: re.Pattern) -> bool:
        return any(pattern.fullmatch(word) for word in self.words[i])

    def splits(self, i: str) -> bool:
        return self.kind[i] in ("client", "load_balancer")

    def suited(self, ids: list[str], action: Action, entry: bool = False) -> list[str]:
        """With a read service beside a write service, each action uses only its own.

        At an entry (a client or load balancer), helpers with no path to the data are left out, but never a part
        that is named for this action: a write service that saves nothing should fail, not be skipped."""
        reads, writes = ([i for i in ids if self.named(i, p)] for p in (READS, WRITES))
        both = {*reads} & {*writes}
        mine, other = (writes, reads) if action.writes else (reads, writes)
        named = [i for i in mine if i not in both]
        if named:
            return named
        ids = [i for i in ids if i in both or i not in other] or ids
        return [i for i in ids if entry and self.saves(i, action)] or ids

    def _extras(self, i: str) -> frozenset[str]:
        """Targets that users can do without, such as analytics."""
        targets = self.graph.targets(i)

        def extra(t: str) -> bool:
            if self.named(t, EXTRA) or self.kind[i] in KEEPS_DATA:
                return True
            if self.kind[t] == "queue":
                behind = self.graph.targets(t)
                return bool(behind) and all(self.named(b, EXTRA) or self.graph.targets(b)
                                            and all(self.named(x, EXTRA) for x in self.graph.targets(b)) for b in behind)
            # Files kept beside a database, such as photos, are not what the actions here are about.
            return self.kind[t] == "storage" and any(self.kind[x] == "database" for x in targets)

        found = frozenset(t for t in targets if extra(t))
        return found if len(found) < len(targets) or self.kind[i] in KEEPS_DATA else frozenset()

    def uses(self, i: str, action: Action) -> list[str]:
        """The targets this action needs, going out from part i."""
        targets = [t for t in self.graph.targets(i) if t not in self.extras(i)]
        if self.splits(i):
            if self.kind[i] == "client":  # files from a CDN are fetched beside the main request
                targets = [t for t in targets if self.kind[t] not in ("cdn", "storage")] or targets
            return self.suited(targets, action, entry=True)
        if not action.writes:
            targets = [t for t in targets if self.kind[t] != "queue" and not self.named(t, MAKES_IDS)]
            targets = [t for t in targets if self.kind[t] != "worker"] or targets  # background work isn't part of a read
        return [t for kind in dict.fromkeys(self.kind[t] for t in targets)
                for same in [[t for t in targets if self.kind[t] == kind]]
                for t in (same if kind == "cache" else self.suited(same, action))]  # one read may need several caches, such as feeds and posts

    def _path(self, i: str, writes: bool) -> bool:
        if self.kind[i] in KEEPS_DATA:
            return True
        if self.kind[i] == "queue" and not writes:
            return False  # nobody can wait for an answer from a queue
        if self.kind[i] == "cache" and not writes and i in self.fed:
            return True  # workers keep it filled, so reads can be answered from it alone
        return any(self._saves(t, writes) for t in self.uses(i, Action(name="any", rps=1, writes=writes)))

    def saves(self, i: str, action: Action) -> bool:
        """Is there a path from here to the data?"""
        return self._saves(i, action.writes)

    def starts(self, order: list[str], action: Action) -> list[str]:
        clients = [i for i in order if self.kind[i] == "client"]
        roots = clients or [i for i in order if not any(e.target == i for e in self.graph.edges)]
        return self.suited(roots, action, entry=True)


def simulate(graph: Graph, actions: list[Action], traffic: float = 1, killed: list[str] | None = None) -> SimResult:
    if not graph.nodes:
        return SimResult(success_rate=0, nodes={}, events=["The diagram is empty."])
    killed = killed or []
    if any(e.source not in {n.id for n in graph.nodes} or e.target not in {n.id for n in graph.nodes}
           for e in graph.edges):
        raise ValueError("The diagram has a connection to a missing part.")
    if any(a.channels for a in actions):
        from .delivery import simulate_delivery  # it builds on this module
        return simulate_delivery(graph, actions, traffic, killed)
    order = topological(graph)
    design = _Design(graph)
    part, kind = design.part, design.kind
    label = {n.id: n.label for n in graph.nodes}
    left = {i: part[i].replicas - (i in killed and kind[i] != "client") for i in order}
    shards = {i: part[i].shards if kind[i] == "database" else 1 for i in order}
    up = {i: left[i] > 0 or shards[i] > 1 for i in order}  # losing one shard leaves the others running
    load = {i: [0.0] * len(actions) for i in order}
    limit: dict[str, float] = {}
    served: dict[str, float] = {}  # the share of its requests that a part can handle

    def measure(i: str) -> None:
        total, each = sum(load[i]), CAPACITY[kind[i]]
        if kind[i] != "database":
            limit[i] = each * left[i] if kind[i] != "client" else each
            if kind[i] == "cache" and i in design.fed and left[i] > 1 and total and any(a.reaches for a in actions):
                writes = sum(amount for amount, a in zip(load[i], actions) if a.writes)
                limit[i] *= total / (total + writes)  # the second copy of each update takes room too
            served[i] = 1.0 if total <= limit[i] else limit[i] / total
            return
        writes = sum(amount for amount, a in zip(load[i], actions) if a.writes)
        served[i], limit[i] = database_share(part[i], left[i], total - writes, writes)

    def running(ids: list[str]) -> list[str]:
        return [t for t in ids if up[t]]

    def needed(i: str, a: Action) -> list[str]:
        """Like uses(), but if a separate read copy is down, the main database answers instead."""
        chosen = design.uses(i, a)
        databases = [t for t in chosen if kind[t] == "database"]
        if a.writes or not databases or running(databases):
            return chosen
        spare = running([t for t in graph.targets(i) if kind[t] == "database" and t not in design.extras(i)])
        return [t for t in chosen if t not in databases] + (spare or databases)

    def cached(i: str, a: Action) -> bool:
        """Does a cache beside this part answer most of its reads?"""
        return not a.writes and any(kind[t] == "cache" and up[t] and sum(amount * copies_of(i, t, b) for amount, b in zip(load[i], actions)) <= limit_of_cache(t)
                                    for t in needed(i, a))

    def prepared(i: str, a: Action) -> bool:
        """Do workers keep a running cache filled, so that this read needs no building?"""
        return any(t in design.fed and kind[t] == "cache" and up[t] for t in [i, *needed(i, a)])

    def copies_of(i: str, t: str, a: Action) -> float:
        """How many requests part t gets for each one that part i sends on."""
        jobs = max(1, -(-a.reaches // JOB))
        if a.writes and a.reaches and kind[t] == "worker" and kind[i] != "worker":
            return jobs
        if a.writes and a.reaches and kind[i] == "worker" and kind[t] == "cache":
            return a.reaches / jobs
        return a.builds if not a.writes and kind[t] in ("database", "cache") and kind[i] != "cache" and not prepared(i, a) else 1

    def files(t: str) -> bool:
        """Photos and other files beside the data, or the CDN in front of them."""
        return kind[t] == "storage" and any(t in design.extras(i) for i in order) or \
            kind[t] == "cdn" and any(kind[x] == "storage" for x in graph.targets(t)) and all(kind[x] == "storage" for x in graph.targets(t))

    def limit_of_cache(t: str) -> float:
        return CAPACITY["cache"] * left[t]

    for n, a in enumerate(actions):
        starts = design.starts(order, a)
        for i in starts:
            load[i][n] = a.rps * traffic / len(starts)

    for i in order:
        measure(i)
        for n, a in enumerate(actions):
            # A dead cache is bypassed, so its traffic carries on to whatever is behind it.
            passed = load[i][n] * (1 if kind[i] == "cache" else served[i])
            if not passed:
                continue
            if design.splits(i):
                healthy = running(needed(i, a))
                for t in healthy:
                    load[t][n] += passed / len(healthy)
                continue
            if not a.writes and up[i] and (kind[i] == "cache" or kind[i] == "cdn" and a.shared):
                passed *= 1 - CACHE_HIT
            for t in needed(i, a):
                load[t][n] += copies_of(i, t, a) * (passed * (1 - CACHE_HIT) if kind[t] in KEEPS_DATA and cached(i, a) else passed)
            for t in design.extras(i):
                if (a.writes or kind[i] not in KEEPS_DATA) and not files(t):
                    load[t][n] += passed

    def works(i: str, a: Action, late: bool = False) -> float:
        """The share of this action that succeeds from here on. Work behind a queue may be late, but not lost."""
        behind_now = kind[i] == "worker" and a.reaches  # feeds that fall behind are not caught up during the peak
        own = served[i] if not late or behind_now else (1 - 1 / shards[i] if left[i] == 0 else 1.0)
        if kind[i] in KEEPS_DATA:
            return own
        targets = needed(i, a)
        if design.splits(i):
            healthy = running(targets)
            return own * sum(works(t, a, late) if design.saves(t, a) else 0 for t in healthy) / len(healthy) if healthy else 0
        if kind[i] == "queue":
            return own * (min(works(t, a, True) for t in targets) if targets else 0)
        if kind[i] == "cache":
            if not a.writes and i in design.fed and not targets:
                return own
            behind = 1.0 if targets else 0.0
            for t in targets:
                behind *= works(t, a, late)
            return behind if a.writes or not up[i] else CACHE_HIT * own + (1 - CACHE_HIT) * behind
        if kind[i] == "cdn":
            behind = works(targets[0], a, late) if targets else 0
            return own * (CACHE_HIT + (1 - CACHE_HIT) * behind if a.shared and not a.writes else behind)

        stores = [t for t in targets if kind[t] in KEEPS_DATA]
        caches = [t for t in targets if kind[t] == "cache"]
        saved_now = any(design.saves(t, a) for t in targets if kind[t] != "queue")
        for t in targets:
            if kind[t] == "queue":
                # If the data is already saved, users only need the queue to accept the rest.
                own *= served[t] if saved_now else works(t, a, late)
            elif t not in stores and t not in caches:
                own *= works(t, a, late) if design.saves(t, a) else works_alone(t, a, late)
        data = 1.0
        for t in stores:
            data *= works(t, a, late)
        inline = [t for t in caches if graph.targets(t)]
        if a.writes:
            for t in inline if not stores else []:
                data *= works(t, a, late)
        elif inline and not stores:
            for t in inline:
                data *= works(t, a, late)
        elif caches and not stores and not any(design.saves(t, a) for t in targets if t not in caches):
            data = max(works(t, a, late) for t in caches)
        elif cached(i, a):
            # Feed updates can overload a cache that workers fill, and then its reads fail too.
            answered = max(served[t] if t in design.fed else 1 for t in caches if up[t])
            data = CACHE_HIT * answered + (1 - CACHE_HIT) * data
        return own * data

    def works_alone(i: str, a: Action, late: bool) -> float:
        """A helper that keeps no data, such as a login service. It only has to answer."""
        own = served[i] if not late else float(up[i])
        for t in needed(i, a):
            if kind[t] != "cache":
                own *= works_alone(t, a, late)
        return own

    results, events, notes = {}, [], []
    done, unsaved = [], []
    for a in actions:
        starts = design.starts(order, a)
        found = [design.saves(i, a) for i in starts]
        rate = sum(works(i, a) if ok else 0 for i, ok in zip(starts, found)) / len(starts)
        done.append(ActionResult(name=a.name, rate=round(rate, 4)))
        if not any(found):
            unsaved.append(a.name)
    keeps = any(kind[i] in KEEPS_DATA for i in order)
    if unsaved and not keeps:
        events.append("Nothing in this design keeps the data safely.")
    else:
        events += [f"{name}: there is no path from the user to the data." for name in unsaved]

    optional = {t for i in order for t in design.extras(i) if kind[i] not in KEEPS_DATA}
    queued = [i for i in order if kind[i] == "queue" and i not in optional and sum(load[i])]
    if queued:
        writing = next((a for a in actions if a.writes), actions[0])
        done.append(ActionResult(name=QUEUED, rate=round(min(works(i, writing, True) for i in queued), 4)))
        events += [f"Nothing takes the work out of {label[i]}." for i in queued if not graph.targets(i)]

    for i in order:
        total, most = sum(load[i]), limit[i]
        if left[i] == 0 and shards[i] > 1:
            status = "down"
            events.append(f"One shard of {label[i]} is down with no spare copy, so the data in it can't be reached.")
        elif not up[i]:
            status = "down"
            events.append(f"{label[i]} is down, but users can do the main actions without it." if i in optional
                          else f"{label[i]} is down: it had no spare copy.")
        elif total > most:
            status = "overloaded"
            events.append(f"{label[i]} is overloaded: it gets about {rough(total)} QPS, and can handle about {rough(most)}." if rough(total) != rough(most)
                          else f"{label[i]} is overloaded: it gets slightly more than the {rough(most)} QPS or so that it can handle.")
        elif total == 0:
            status = "idle"
        else:
            status = "hot" if total > 0.7 * most else "ok"
        if i in killed and left[i] > 0:
            events.append(f"{label[i]} lost a copy and kept running.")
        results[i] = NodeResult(load=round(total, 1), capacity=None if most == float("inf") else round(most, 1),
                                status=status)
        if files(i):
            notes.append(f"{label[i]} is for files such as photos. We don't count that traffic here.")
        elif i in optional:
            notes.append(f"{label[i]} is treated as an extra: users can do the main actions without it.")
        elif status == "idle" and not killed and kind[i] != "client":
            notes.append(f"{label[i]} isn't used by the actions tested here.")
        if kind[i] == "database" and part[i].replicas > 1:
            notes.append(f"The spare copies of {label[i]} only wait to take over. They don't answer reads."
                         if part[i].standby else
                         f"The copies of {label[i]} share the reads, but each one still has to store every write.")
    for a in actions:
        if a.reaches and any(kind[i] == "worker" and kind[t] == "cache" for i in order for t in graph.targets(i)):
            notes.append(f"Workers add each post to about {a.reaches} feeds, up to {JOB} feeds in one job, so feeds are ready before they are opened.")
            notes += [f"Each feed is kept on two servers of {label[i]}, so losing one loses no feeds. Each update is written twice."
                      for i in order if kind[i] == "cache" and i in design.fed and part[i].replicas > 1]
        elif a.builds > 1 and any(kind[i] == "database" and sum(load[i]) for i in order) and not any(kind[i] == "cache" and i in design.fed for i in order):
            notes.append(f"Each feed is built when it is opened. We count that as {a.builds} database queries, because it needs recent posts from many accounts." + (" A cache in front of the database gets one lookup for each of them." if any(kind[i] == "cache" and sum(load[i]) for i in order) else ""))
    for i in order:
        both = [label[t] for t in dict.fromkeys(t for a in actions for t in design.uses(i, a)) if kind[t] == "database"]
        if len(both) > 1 and any(sum(kind[t] == "database" for t in design.uses(i, a)) > 1 for a in actions):
            notes.append(f"{' and '.join(both)} are treated as different data, so each request needs all of them. "
                         "If they are shards or copies of one database, say so.")
    return SimResult(success_rate=min(a.rate for a in done), actions=done, nodes=results,
                     events=events or ["Everything held up."], notes=notes,
                     extras=sorted(optional), unsaved=bool(unsaved))
