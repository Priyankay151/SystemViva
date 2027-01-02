"""The load model for a problem that sends things out through other companies, such as push, SMS and email providers.

It answers four questions that the general model in simulate.py doesn't ask:

- Does every notification reach a provider for its own channel?
- Do urgent notifications wait behind a campaign? In one shared queue they do: millions of campaign notifications arrive
  at once, and a queue hands work out in order.
- What happens when a provider fails? Each call then waits until it times out, which takes TIMEOUT times as long. A part
  that serves every channel can run out of capacity, and the other channels suffer. Behind a queue the notification
  waits and is retried, and without one it is lost.
- Who writes to the database? One write when a notification is accepted, one with the result, and one read of the user's
  contact details and preferences. A campaign reads each user once, so a cache doesn't help it.

One request starts a campaign. The parts in front of a queue or worker handle only that request, and a worker that splits
the list of users for another queue handles BATCH of them in one job.
A part that sends the campaign slowly into a shared queue, such as a scheduler, leaves room for urgent notifications.
A worker that nothing calls, but that uses the database, looks there for saved notifications and sends them. So the
database can do the job of a queue, or keep what has to be retried.
Names tell us which queue, worker or provider is for what. Whatever is assumed is listed in `notes`.
"""
import re

from .graph import Edge, Graph
from .simulate import (CACHE_HIT, CAPACITY, READS, Action, ActionResult, NodeResult, SimResult, database_share, rough,
                       topological)

PUSH_LIMIT = 10_000  # notifications a second that one push provider accepts from us: Firebase allows 600,000 a minute by default
BATCH = 1_000
TIMEOUT = 10  # a call takes about 200 ms, and we give up after 2 seconds
WRITES, LOOKUPS = 2, 1  # for each notification, as in content/notification-service/pack.json

CHANNELS = {"push": re.compile(r"push|fcm|firebase|apns|apn|apple|ios|android"),
            "sms": re.compile(r"sms|twilio|text|msg91"),
            "email": re.compile(r"emails?|e?mail|ses|sendgrid|mailgun|smtp")}
SAID = {"push": "push", "sms": "SMS", "email": "email"}
DEVICES = re.compile(r"apns|apn|apple|ios"), re.compile(r"fcm|firebase|android")  # one can't stand in for the other
URGENT = re.compile(r"urgent|transactional|high|critical|priority|otp|login|instant|immediate|fast|express|realtime|real|p0")
BULK = re.compile(r"campaigns?|bulk|promotional|promotions?|promos?|marketing|low|slow|batch|normal|regular|default|p2|p3")
SLOWLY = re.compile(r"schedulers?|throttl(?:e|er|ed|ing)|limit|limits|limiter|limiting|pacer|pacing|bucket")
IN_ORDER = re.compile(r"priority|prioriti[sz]ed")  # one queue that hands out the most important work first
OUTSIDE = re.compile(r"providers?|vendors?|external|third|twilio|sendgrid|mailgun|msg91|firebase|fcm|apns")
USERS = re.compile(r"users?|preferences?|contacts?|profiles?|devices?|settings?")
EXTRA = re.compile(r"analytics|metrics|statistics|stats|monitoring")


class _Stream:
    """One action on one channel."""
    def __init__(self, action: Action, channel: str, rps: float):
        self.action, self.channel, self.rps, self.bulk = action, channel, rps, action.bulk


class _Routes:
    def __init__(self, graph: Graph):
        self.graph = graph
        self.kind = {n.id: n.type for n in graph.nodes}
        self.words = {n.id: re.findall(r"[a-z0-9]+", f"{n.label} {n.id}".lower().replace("_", " ")) for n in graph.nodes}
        self.extra = {i for i in self.kind if self.named(i, EXTRA)}
        self.outside = {i for i in self.kind if self.kind[i] == "service" and not graph.targets(i) and i not in self.extra
                        and (self.named(i, OUTSIDE) or any(self.named(i, p) for p in CHANNELS.values()))}
        called = {e.target for e in graph.edges}
        self.polls: dict[str, list[str]] = {}  # worker -> the databases where it looks for work
        for w in [w for w in self.kind if self.kind[w] == "worker" and any(self.reaches(w, c) for c in CHANNELS)]:
            drawn = [e.source for e in graph.edges if e.target == w and self.kind[e.source] == "database"]  # some draw the arrow this way
            if found := drawn or [t for t in graph.targets(w) if self.kind[t] == "database" and w not in called]:
                self.polls[w] = found

    def after(self, i: str) -> list[str]:
        """Where work goes from part i. From a database it goes to the workers that look there for it."""
        if self.kind[i] == "database":
            return [w for w, found in self.polls.items() if i in found]
        return [t for t in self.graph.targets(i) if i not in self.polls or self.kind[t] != "database"]

    def order(self) -> list[str]:
        edges = [e for e in self.graph.edges if e.source not in self.polls or self.kind[e.target] != "database"]
        edges = [e for e in edges if self.kind[e.source] != "database"]
        edges += [Edge(source=d, target=w) for w, found in self.polls.items() for d in found]
        return topological(Graph(nodes=self.graph.nodes, edges=edges))

    def to_queue(self, i: str, s: "_Stream") -> bool:
        return any(self.kind[t] == "queue" or self.to_queue(t, s) for t in self.next(i, s))

    def named(self, i: str, pattern: re.Pattern) -> bool:
        return any(pattern.fullmatch(w) for w in self.words[i])

    def urgent(self, i: str) -> bool:
        return self.named(i, URGENT) and not self.named(i, BULK)

    def fits(self, i: str, channel: str) -> bool:
        """A part named for other channels only is not for this one."""
        named = [c for c, p in CHANNELS.items() if self.named(i, p)]
        return not named or channel in named

    def reaches(self, i: str, channel: str) -> bool:
        if not self.fits(i, channel) or i in self.extra:
            return False
        return i in self.outside or any(self.reaches(t, channel) for t in self.after(i))

    def next(self, i: str, s: _Stream) -> list[str]:
        """Where this notification goes from part i, on its way to a provider."""
        ids = [t for t in self.after(i) if self.reaches(t, s.channel)]
        entry = self.kind[i] in ("client", "load_balancer", "cdn")  # here a rate limiter is for requests
        bulk = [t for t in ids if self.named(t, BULK) or self.named(t, SLOWLY) and not entry]  # only a campaign is sent slowly on purpose
        urgent = [t for t in ids if self.urgent(t)]
        if any(self.kind[t] == "queue" for t in ids):  # a worker or service between here and a queue splits the campaign
            bulk += [t for t in ids if t not in bulk + urgent and t not in self.outside and self.kind[t] in ("worker", "service") and self.to_queue(t, s)]
        mine, other = (bulk, urgent) if s.bulk else (urgent, bulk)
        ids = mine or [t for t in ids if t not in other] or ids
        ids = [t for t in ids if self.named(t, CHANNELS[s.channel])] or ids
        # With a queue beside a direct call, the queue is the way there.
        for group in (("queue",), ("worker",), ("load_balancer", "cdn", "service")):
            chosen = [t for t in ids if self.kind[t] in group and t not in self.outside]
            if chosen and group == ("queue",) and (guess := self.guess(chosen)):
                return [guess] if s.bulk else [t for t in chosen if t != guess]
            if chosen:
                return chosen
        return ids

    def guess(self, queues: list[str]) -> str:
        """Two or more queues, and no name says which one is for campaigns. Assume the one that leads to the fewest
        channels, because a campaign uses only push. If that doesn't settle it, the one with the most workers, or the last."""
        if len(queues) < 2 or any(self.named(q, URGENT) or self.named(q, BULK) for q in queues):
            return ""
        copies = {n.id: n.replicas for n in self.graph.nodes}
        return max(enumerate(queues), key=lambda q: (-sum(self.reaches(q[1], c) for c in CHANNELS),
                                                     sum(copies[t] for t in self.graph.targets(q[1]) if self.kind[t] == "worker"), q[0]))[1]

    def splits(self, i: str, s: _Stream) -> bool:
        """A part that only puts a campaign's users into another queue, or the queue in front of it."""
        return any(self.splits(t, s) for t in self.next(i, s)) if self.kind[i] == "queue" else self.to_queue(i, s)

    def data(self, i: str, seen: frozenset = frozenset()) -> list[str]:
        """The databases, caches and helpers (such as a preferences service) that part i asks."""
        found: list[str] = []
        for t in self.graph.targets(i):
            helper = self.kind[t] == "service" and t not in self.outside and not any(self.reaches(t, c) for c in CHANNELS)
            if t in self.extra or t in seen or not (helper or self.kind[t] in ("cache", "database")):
                continue
            found += [t, *self.data(t, seen | {t})]
        return [*dict.fromkeys(found)]


def simulate_delivery(graph: Graph, actions: list[Action], traffic: float, killed: list[str]) -> SimResult:
    routes = _Routes(graph)
    topological(graph)  # refuses a loop
    order = routes.order()
    kind, outside = routes.kind, routes.outside
    part = {n.id: n for n in graph.nodes}
    label = {i: part[i].label for i in order}
    left = {i: 0 if i in outside and i in killed else part[i].replicas - (i in killed and kind[i] != "client") for i in order}
    shards = {i: part[i].shards if kind[i] == "database" else 1 for i in order}
    up = {i: left[i] > 0 or shards[i] > 1 for i in order}
    streams = [_Stream(a, c, a.rps * share * traffic) for a in actions for c, share in a.channels.items()]
    starts = [i for i in order if kind[i] == "client"] or [i for i in order if not any(e.target == i for e in graph.edges)]
    starts = [i for i in starts if kind[i] not in ("database", "cache") and i not in outside] or starts

    def choices(i: str, s: _Stream) -> list[str]:
        """The parts that can take this notification now. A spare provider or server takes over if one is down."""
        ids = routes.next(i, s)
        groups = [[t for t in ids if t in outside and routes.named(t, d)] for d in DEVICES]
        if all(groups):  # Apple and Android devices each have their own provider
            return ids
        return [t for t in ids if up[t]] or ids

    # 1. Follow each notification to its provider.
    flow = {i: [0.0] * len(streams) for i in order}
    behind = {i: [False] * len(streams) for i in order}  # has it been through a queue or a worker?
    queued = {i: [False] * len(streams) for i in order}
    paced = {i: [False] * len(streams) for i in order}  # does something send it slowly into this queue?
    for n, s in enumerate(streams):
        mine = [i for i in starts if routes.reaches(i, s.channel)]
        for i in mine:
            flow[i][n] = s.rps / len(mine)
    for i in order:
        for n, s in enumerate(streams):
            if not flow[i][n]:
                continue
            behind[i][n] |= kind[i] in ("queue", "worker")
            queued[i][n] |= kind[i] in ("queue", "database")
            ids = choices(i, s)
            for t in ids:
                flow[t][n] += flow[i][n] / len(ids)
                behind[t][n] |= behind[i][n]
                queued[t][n] |= queued[i][n]
                alone = not any(flow[i][m] for m, other in enumerate(streams) if not other.bulk)
                paced[t][n] |= paced[i][n] or routes.named(i, SLOWLY) and (alone or kind[t] == "queue")  # one in front of the whole service limits requests

    def hands_over(i: str, s: _Stream) -> bool:
        return any(kind[t] in ("queue", "worker") or hands_over(t, s) for t in routes.next(i, s))

    def real(i: str, n: int) -> bool:
        """Does part i handle each notification, or only the one request that starts a campaign?"""
        s = streams[n]
        return not s.bulk or behind[i][n] or kind[i] == "service" and not hands_over(i, s)

    def dead(i: str, s: _Stream) -> bool:
        """Does this part wait for an answer from a provider that is down? Work handed to a queue isn't waited for."""
        return any(not up[t] if t in outside else kind[t] != "queue" and dead(t, s) for t in choices(i, s))

    def capacity(i: str) -> float:
        if i in outside:  # SMS and email limits differ so much that we don't guess them
            return (PUSH_LIMIT if routes.fits(i, "push") else float("inf")) if up[i] else 0
        each = CAPACITY["cache"] if kind[i] == "service" and routes.named(i, SLOWLY) else CAPACITY[kind[i]]
        return each * (left[i] if kind[i] != "client" else 1)

    # 2. Add up the work of each part.
    load = {i: [0.0] * len(streams) for i in order}
    usual = {i: [0.0] * len(streams) for i in order}  # the same, if no call had to time out
    reads, writes = {i: 0.0 for i in order}, {i: 0.0 for i in order}
    asks = {(i, n): routes.data(i) for i in order for n in range(len(streams)) if flow[i][n] and i not in outside and kind[i] != "database"}
    for i in order:
        for n, s in enumerate(streams):
            if flow[i][n] and real(i, n) and kind[i] != "database":
                usual[i][n] = flow[i][n] / (BATCH if s.bulk and routes.splits(i, s) else 1)
                waits = kind[i] in ("service", "worker") and i not in outside and not routes.named(i, SLOWLY) and dead(i, s)
                load[i][n] = usual[i][n] * (TIMEOUT if waits else 1)
    unsaved = []
    for n, s in enumerate(streams):
        callers = [i for i in order if any(kind[t] == "database" for t in asks.get((i, n), []))]
        if not callers:
            unsaved.append(n)
            continue
        after = [i for i in callers if behind[i][n]]
        before = [i for i in callers if not behind[i][n]]
        if s.bulk and after:
            before = []  # one row for the campaign is nothing
        knows = [i for i in callers if any(routes.named(t, USERS) for t in asks[i, n])]  # asks a preferences service or database
        jobs = [(before or after, 1, 0), (after or before, WRITES - 1, 0), (knows or after or before, 0, LOOKUPS)]
        for who, wrote, looked in jobs:
            total = sum(flow[i][n] for i in who)
            for i in who:
                amount, ids = s.rps * flow[i][n] / total, asks[i, n]
                databases = [t for t in ids if kind[t] == "database"]
                users = [t for t in databases if routes.named(t, USERS) or routes.named(t, READS)]
                has_cache = [t for t in ids if kind[t] == "cache" and up[t]]
                for t in ids:
                    if kind[t] == "service":
                        load[t][n] += amount * looked
                    elif kind[t] == "cache":
                        load[t][n] += amount * looked
                    else:
                        if t in (users or databases):
                            looks = amount * looked * (1 - CACHE_HIT if has_cache and not s.bulk else 1)
                            reads[t] += looks
                            load[t][n] += looks
                        if t in ([x for x in databases if x not in users] or databases):
                            writes[t] += amount * wrote
                            load[t][n] += amount * wrote

    # 3. What share of its work can each part do?
    limit, served = {}, {}
    for i in order:
        total = sum(load[i])
        if kind[i] == "database":
            served[i], limit[i] = database_share(part[i], left[i], reads[i], writes[i])
        else:
            limit[i] = capacity(i)
            served[i] = 1.0 if total <= limit[i] else limit[i] / total

    def mixed(i: str, n: int) -> bool:
        """An urgent notification in the same queue as a campaign, with nothing that puts it first."""
        if all(kind[t] == "queue" for t in choices(i, streams[n])):
            return False  # topics inside Kafka, or a broker in front of its queues: the work is kept apart there
        return kind[i] == "queue" and not streams[n].bulk and not routes.named(i, IN_ORDER) and any(flow[i][m] and s.bulk and not paced[i][m] for m, s in enumerate(streams))

    def share(i: str, n: int, load: dict[str, list[float]] = load) -> float:
        first = [m for m, s in enumerate(streams) if not s.bulk]
        if n not in first and queued[i][n] and any(load[i][m] and queued[i][m] for m in first):
            rest = max(0.0, limit[i] - sum(load[i][m] for m in first))  # the urgent queue is emptied first
            return min(1.0, rest / load[i][n]) if load[i][n] else 1.0
        if n in first and queued[i][n]:
            total = sum(load[i][m] for m in first)
            return min(1.0, limit[i] / total) if total else 1.0
        return min(1.0, limit[i] / sum(load[i])) if sum(load[i]) else 1.0

    def retried(i: str, n: int) -> bool:
        """Does a worker find this notification in the database, and try the provider again when it is back?"""
        saved = {t for (_, m), ids in asks.items() if m == n for t in ids}
        return i in outside and any(saved & {*found} and up[w] and routes.reaches(w, streams[n].channel) for w, found in routes.polls.items())

    def works(i: str, n: int, seen: frozenset = frozenset()) -> float:
        """The share of these notifications that are handled in time from here on. One that waits for a provider to come
        back counts as handled. `seen` holds the databases already counted, so one slow database counts once."""
        s = streams[n]
        if i in outside and not up[i]:
            return float(queued[i][n] or retried(i, n))
        if not up[i] or mixed(i, n):
            return 0
        ids = choices(i, s)
        if i not in outside and not ids:
            return 0
        if kind[i] == "database":  # the parts that save there already count how well it keeps up
            return sum(works(t, n, seen) for t in ids) / len(ids)
        waits = (queued[i][n] or any(retried(t, n) for t in _ends(i, s))) and any(not up[t] for t in _ends(i, s))
        rate = share(i, n, usual if waits else load)  # its own retries can wait, but the usual work must fit
        for t in asks.get((i, n), []):
            if kind[t] != "cache" and t not in seen:
                rate *= served[t] if up[t] else 0
        seen |= {*asks.get((i, n), [])}
        return rate * (sum(works(t, n, seen) for t in ids) / len(ids) if ids else 1)

    def _ends(i: str, s: _Stream) -> set[str]:
        return {i} if i in outside else {e for t in choices(i, s) for e in _ends(t, s)}

    # 4. Say what happened.
    rate = []
    for n, s in enumerate(streams):
        mine = [i for i in starts if flow[i][n]]
        rate.append(sum(works(i, n) for i in mine) / len(mine) if mine and n not in unsaved else 0)
    done = [ActionResult(name=a.name, rate=round(sum(r * s.rps for r, s in zip(rate, streams) if s.action is a)
                                                 / sum(s.rps for s in streams if s.action is a), 4)) for a in actions]
    events, notes, results, cause = [], [], {}, ""
    missing = [SAID[c] for c in CHANNELS if any(s.channel == c and not any(flow[i][n] for i in starts) for n, s in enumerate(streams))]
    if missing:
        events.append(f"Nothing in this design sends {_either(missing)} notifications to a provider.")
    if not any(kind[i] == "database" for i in order):
        events.append("Nothing in this design keeps the data safely.")
    else:
        events += [f"{name}: nothing on its path saves the notification." for name in
                   dict.fromkeys(streams[n].action.name for n in unsaved if any(flow[i][n] for i in starts))]
    for i in order:
        late = [SAID[s.channel] for n, s in enumerate(streams) if flow[i][n] and mixed(i, n)]
        if late:
            cause = "order"
            events.append(f"Urgent {_and(late)} notifications wait behind the campaign in {label[i]}, so they arrive minutes late.")
        total, most = sum(load[i]), limit[i]
        if i in outside and not up[i]:
            status = "down"
            waits = any(flow[i][n] and (queued[i][n] or retried(i, n)) for n in range(len(streams)))
            cause = cause or ("" if waits or not any(flow[i]) else "lost")
            events.append(f"{label[i]} is down. " + ("Its notifications are kept, and are sent when it is back. Nothing is lost." if waits
                          else "Nothing tries its notifications again, so they are lost." if any(flow[i]) else "Another provider takes over."))
        elif left[i] == 0:
            status = "down"
            events.append(f"One shard of {label[i]} is down with no spare copy, so the data in it can't be reached." if shards[i] > 1
                          else f"{label[i]} is down, but users can do the main actions without it." if i in routes.extra
                          else f"{label[i]} is down: it had no spare copy.")
        elif total > most:
            status = "overloaded"
            slow = any(load[i][n] and real(i, n) and flow[i][n] and dead(i, s) for n, s in enumerate(streams)) and i not in outside
            cause = cause or ("slow" if slow else "")
            unit = "jobs a second" if kind[i] == "worker" else "QPS"
            events.append(f"{label[i]} is overloaded: calls to the failed provider wait until they time out, and use up its capacity." if slow
                          else f"{label[i]} gets about {rough(total)} notifications a second, and accepts about {rough(most)}." if i in outside
                          else f"{label[i]} is overloaded: it gets about {rough(total)} {unit}, and can handle about {rough(most)}." if rough(total) != rough(most)
                          else f"{label[i]} is overloaded: it gets slightly more than the {rough(most)} {unit} or so that it can handle.")
        else:
            status = "idle" if not total else "hot" if total > 0.7 * most else "ok"
        if i in killed and left[i] > 0:
            events.append(f"{label[i]} lost a copy and kept running.")
        results[i] = NodeResult(load=round(total, 1), capacity=None if most == float("inf") else round(most, 1), status=status, outside=i in outside)
        if i in outside:
            notes.append(f"{label[i]} is treated as another company's service. " + (
                "We assume that you agreed on a high enough rate limit with it." if not routes.fits(i, "push") else f"We assume that it accepts about {rough(PUSH_LIMIT)} notifications a second from us."))
        elif i in routes.extra:
            notes.append(f"{label[i]} is treated as an extra: users can do the main actions without it.")
        elif i in routes.polls and not any(flow[i]):
            notes.append(f"Nothing calls {label[i]}, so we assume that it looks in the database for notifications that still have to be sent.")
        elif not total and not any(flow[i]) and not killed and kind[i] != "client":
            notes.append(f"{label[i]} isn't used by the actions tested here.")
        if kind[i] == "database" and part[i].replicas > 1:
            notes.append(f"The spare copies of {label[i]} only wait to take over. They don't answer reads." if part[i].standby
                         else f"The copies of {label[i]} share the reads, but each one still has to store every write.")
    if any(s.bulk and behind[i][n] for i in order for n, s in enumerate(streams)):
        notes.append("One request starts a campaign. Behind it, each user gets a separate notification, and that is the work we count.")
    for i in order:
        queues = [t for t in graph.targets(i) if kind[t] == "queue" and any(flow[t])]
        if guess := routes.guess([q for q in queues if routes.fits(q, "push")]):
            notes.append(f"The names don't say which queue is for campaigns. We assume that it is {label[guess]}, and that the others are for urgent notifications.")
    for i in dict.fromkeys(i for i in order for e in graph.edges if e.source == i and any(paced[e.target]) and routes.named(i, SLOWLY)):
        notes.append(f"{label[i]} sends the campaign slowly, so urgent notifications don't wait behind it.")
    if any(kind[i] == "worker" and len({s.bulk for n, s in enumerate(streams) if flow[i][n]}) == 2 and not any(mixed(q, n) for q in order for n in range(len(streams)) if flow[q][n]) for i in order):
        notes.append("Some workers handle both kinds. We assume that they always take urgent notifications first.")
    if any(i in killed for i in outside):
        notes.append("We assume that each call to the failed provider waits about 2 seconds before it fails, and that nothing stops these calls sooner.")
    if any(kind[i] == "cache" and sum(load[i]) for i in order):
        notes.append("The cache helps with urgent notifications. A campaign reads each user only once, so it gets almost no cache hits.")
    if sum(reads.values()) + sum(writes.values()):
        notes.append("We count one database write when a notification is accepted, one with the result, and one read of the user's contact details and preferences.")
    return SimResult(success_rate=min(a.rate for a in done), actions=done, nodes=results, events=events or ["Everything held up."],
                     notes=notes, extras=sorted(routes.extra), unsaved=bool(unsaved) and not missing, cause="no provider" if missing else cause)


def providers(graph: Graph) -> set[str]:
    return _Routes(graph).outside


def _and(names: list[str], word: str = "and") -> str:
    names = [*dict.fromkeys(names)]
    return names[0] if len(names) == 1 else f"{', '.join(names[:-1])} {word} {names[-1]}"


def _either(names: list[str]) -> str:
    return _and(names, "or")
