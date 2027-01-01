"""Steps 6 and 7 for an app where one post reaches many feeds: the design and its choices.

The learner first decides when a post gets into feeds. Their components, sizes, test results and later questions all follow
that choice. Approved separately, so the earlier steps stay as they are:
    python -m app.practice_feed review twitter
    python -m app.practice_feed approve twitter     (only the owner runs this)
"""
import hashlib
import json
import math
import os
import re
import sys
from datetime import date
from functools import cache
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from . import packs, practice_design
from .packs import ROUGH, Strict, fill, rough, show, work_out
from .practice import Write
from .practice_design import Check, Counts, DesignLesson, Fit, Kind, Row, Scenario, Tested, _servers, _shards
from .practice_run import Also, Instead, _applies
from .simulate import CACHE_HIT, JOB

Section = Literal["High-level design", "Choices"]
Method = Literal["write", "read", "both"]
NAMES = {"lb": "load balancer", "app": "app server", "queue": "queue", "worker": "worker", "cache": "cache", "db": "database"}
CACHE_GB = 200  # the memory we assume in one large cache server


class ItemInstead(Strict):
    amount: str
    kind: Kind
    note: str


class Item(Strict):
    text: str
    kind: Kind
    note: str
    instead: list[ItemInstead] = []


class Option(Strict):
    text: str
    keep: str
    effect: str
    fit: Fit
    instead: list[Instead] = []
    also: list[Also] = []
    method: Method | None = None  # only for the question that decides how feeds are filled
    answers: list[str] = []  # one for each thing the question compares
    choose_when: str = ""


class Question(Strict):
    id: str
    section: Section
    ask: str
    given: str = ""  # the facts it depends on, shown before they answer
    given_also: list[Also] = []
    first: bool = False  # asked before the components, because they follow from it
    experienced: bool = False
    only_if: str | None = None
    compare: list[str] = []
    options: list[Option] = Field(min_length=3, max_length=5)


class WriteStep(Write):
    id: str
    section: Section


class FeedSteps(Strict):
    id: str
    parts: list[Item] = Field(min_length=1)
    questions: list[Question]
    writes: list[WriteStep]


class FeedLesson(BaseModel):
    design: DesignLesson
    steps: FeedSteps

    @model_validator(mode="after")
    def they_agree(self):
        wrong, ids = [], [q.id for q in (*self.design.steps.questions, *self.steps.questions)]
        if len(set(ids)) != len(ids):
            wrong.append("Two questions have the same id.")
        if [q.first for q in self.steps.questions].count(True) != 1 or sorted(o.method or "" for o in _fanout(self).options) != ["both", "read", "write"]:
            wrong.append("Exactly one question comes first, and it offers each way to fill a feed.")
        for q in self.steps.questions:
            if any(len(o.answers) != len(q.compare) or bool(o.choose_when) != bool(q.compare) for o in q.options):
                wrong.append(f"{q.id}: answer everything that it compares.")
        if wrong:
            raise ValueError(" ".join(wrong))
        for n in range(3):
            values = known(self, {}, None, _ours_kept(self), {"fanout": n})
            for q in self.steps.questions:
                if [_option(q, o, values)["fit"] for o in q.options].count("ours") != 1 and _asked(q, values):
                    wrong.append(f"{q.id}: exactly one option must be ours.")
                for text in (q.ask, q.given, *(x.say for x in q.given_also), *(t for o in q.options for t in (o.effect, *(x.effect for x in o.instead), *(x.say for x in o.also), *o.answers))):
                    fill(text, values)
            for item in self.steps.parts:
                for text in (item.note, *(x.note for x in item.instead)):
                    fill(text, values)
        if wrong:
            raise ValueError(" ".join(wrong))
        return self


def _fanout(built: FeedLesson) -> Question:
    return next(q for q in built.steps.questions if q.first)


def _ours_kept(built: FeedLesson) -> list[int]:
    return [i for i, f in enumerate(built.design.lesson.steps.features) if f.kind != "extra"]


def _asked(q: Question, values: dict[str, float]) -> bool:
    return q.only_if is None or _applies(q.only_if, values)


def known(built: FeedLesson, assumptions: dict[str, float], target: float | None, kept: list[int], choices: dict[str, int]) -> dict[str, float]:
    """Every number these steps may use. `choices` holds what the learner decided, as the position of each option."""
    lesson = built.design.lesson
    values = practice_design.known(built.design, assumptions, target, kept)

    def picked(options: list, key: str):
        n = choices.get(key, -1)
        return options[n] if 0 <= n < len(options) else None

    def shown(q: Question) -> list[Option]:
        return sorted(q.options, key=lambda o: o.text) if q.compare else q.options  # the order on the screen
    goal = next(g for g in lesson.steps.goals if g.kind == "availability").options
    allowed = picked(goal, "availability") or next(o for o in goal if o.fit == "ours")
    key = picked(next(q for q in built.design.steps.questions if q.id == "split").options, "split")
    posts = next(a.value for a in lesson.pack.requirements.assumptions if a.id == "posts_per_day")
    fresh = picked(next(g for g in lesson.steps.goals if g.kind == "consistency").options, "consistency")
    mine = {q.id: picked(shown(q), q.id) for q in built.steps.questions}
    values |= {"target": float(allowed.text.rstrip("%")) / 100, "no_cache": float(choices.get("cached") == 0), "immediate": float(bool(fresh) and fresh.text == "Immediately"),
               "full_copies": float(bool(mine.get("stored")) and mine["stored"].text.startswith("A full copy")),
               "leaderless": float(bool(mine.get("database")) and "Cassandra" in mine["database"].text),
               "confirm_async": float(bool(mine.get("confirm")) and "primary database" in mine["confirm"].text), "confirm_feeds": float(bool(mine.get("confirm")) and "every follower" in mine["confirm"].text),
               "own_first": float(bool(mine.get("own_post")) and mine["own_post"].fit == "ours"), "large_merged": float(bool(mine.get("large")) and mine["large"].fit == "ours"),
               "removes_ids": float(bool(mine.get("deletes")) and mine["deletes"].fit != "ours"), "deletes_first": float(bool(mine.get("deletes")) and mine["deletes"].fit == "poor"),
               "large_planned": float(bool(mine.get("large")) and mine["large"].fit in ("ours", "fine")),
               "time_key": float(bool(key) and "timestamp" in key.text), "post_key": float(bool(key) and key.text == "Post ID"),
               # More posts a day mean more people using the app, so there are more feeds to keep ready.
               "memory_gb": values["feed_memory_gb"] * values["posts_per_day"] / posts}
    values = _derive(values | {"by_read": 0.0})
    fan = _fanout(built)
    method = (picked(fan.options, fan.id) or next(o for o in fan.options if _option(fan, o, values)["fit"] == "ours")).method
    return _derive(values | {"by_read": float(method == "read"), "by_write": float(method == "write"), "by_both": float(method == "both"), "prepared": float(method != "read")})


def _derive(v: dict[str, float]) -> dict[str, float]:
    """What follows from the traffic, the storage and how feeds are filled. Also used to ask "what if there were ten times more?"."""
    posts, loads, per_shard = v["posts_busy"], v["loads_busy"], v["limit_database"]
    updates, build = posts * v["followers"], loads * v["queries_per_load"]
    jobs, work, space = posts * math.ceil(v["followers"] / JOB), updates + 2 * loads, _shards(v["storage_gb"] / v["server_gb"])
    read_plain = max(space, _shards((posts + build) / per_shard))
    read_cached = max(space, _shards((posts + build * (1 - CACHE_HIT)) / per_shard))
    ready = max(space, _shards((posts + jobs + loads * (1 - CACHE_HIT)) / per_shard))
    simple = build <= ROUGH * per_shard  # one database server can build every feed, as the estimation sheet says
    plain, cached = (read_plain, read_cached) if v["by_read"] else (ready, ready)
    chosen = plain if v["by_read"] and v["no_cache"] else min(plain, cached)  # the learner may have left the cache out
    return v | {"peak_total": posts + loads, "feed_updates": updates, "build_queries": build, "jobs": jobs, "cache_work": work,
                "read_simple": float(simple), "read_close": float(per_shard / ROUGH <= build <= ROUGH * per_shard), "few_posts": float(posts < 1), "read_better": float(simple or bool(v["immediate"])),
                # Many loads can read the same few posts of one popular account, so they all reach one shard.
                "hot": float(loads + build / read_plain > ROUGH * per_shard), "other_key": float(bool(v["time_key"] or v["post_key"])),
                "key_hurts": float(plain > 1 and bool(v["time_key"] or v["post_key"] and v["by_read"])),
                "shards_plain": plain, "shards_cache": cached, "cache_needed": float(cached < plain), "shards_needed": chosen,
                "at_risk": max(1, float(f"{posts / (1 if v['time_key'] else chosen):.2g}")), "sequence_ms": 10 * v["queries_per_load"], "million_seconds": 1_000_000 / v["limit_cache"], "copy_times": max(1, round(v["bytes_per_post"] / v["bytes_per_entry"]))}


def _cache_load(v: dict[str, float], copies: int) -> tuple[float, float]:
    """QPS and memory for the whole cache. With more than one server, each feed is kept on two, so each update is written twice."""
    if v["by_read"]:
        return v["build_queries"], 0  # one lookup for each query that it can save
    return (v["cache_work"], v["memory_gb"]) if copies == 1 else (v["cache_work"] + v["feed_updates"], 2 * v["memory_gb"])


def shard_load(v: dict[str, float], shards: int, with_cache: bool) -> float:
    """The peak QPS on the busiest shard, with the shard key they chose."""
    posts = v["posts_busy"]
    if v["by_read"]:
        reads = v["build_queries"] * (1 - CACHE_HIT if with_cache else 1)
        return posts + reads if v["time_key"] else posts / shards + reads / (1 if v["post_key"] else shards)
    reads = v["loads_busy"] * (1 - CACHE_HIT)
    return posts + reads + v["jobs"] / shards if v["time_key"] else (posts + reads + v["jobs"]) / shards


def _short(amount: float, fair: bool) -> str:
    """Two figures, or three if the division beside it would then look wrong."""
    return "less than 1" if amount < 1 else rough(amount) if fair else show(float(f"{amount:.3g}"))


def load_on(v: dict[str, float], part: str, copies: int) -> tuple[float, float]:
    """What reaches a component at peak, and what that many copies can handle. The database has shard_load instead."""
    if part == "cache":
        return _cache_load(v, copies)[0], copies * v["limit_cache"]
    load, limit = {"lb": ("peak_total", "limit_load_balancer"), "app": ("peak_total", "limit_service"), "queue": ("posts_busy", "limit_queue"), "worker": ("jobs", "limit_worker")}[part]
    return v[load], copies * v[limit]


def sizing(v: dict[str, float], with_cache: bool) -> list[dict]:
    """Our own answer: enough for the peak, plus one spare for every ten servers. A 99.99% target adds a second standby."""
    def divide(amount: float, limit: str | float, unit: str) -> str:
        most = v[limit] if isinstance(limit, str) else limit
        return f"{_short(amount, math.ceil(float(f'{amount:.2g}') / most) == math.ceil(amount / most))} ÷ {show(most)} {unit}"
    rows = []

    def add(part: str, n: int, why: str, shards: int = 1) -> None:
        spares = packs.spares_for(n, v["target"], part == "db")
        rows.append({"part": part, "name": NAMES[part].capitalize(), "why": why, "spares": spares, "copies": n + spares, "shards": shards})

    def simple(part: str, amount: float, limit: str, unit: str) -> None:
        n = math.ceil(amount / v[limit])
        add(part, n, f"{divide(amount, limit, unit)}, so {show(n)}")
    simple("lb", v["peak_total"], "limit_load_balancer", "QPS")
    simple("app", v["peak_total"], "limit_service", "QPS")
    if not v["by_read"]:
        simple("queue", v["posts_busy"], "limit_queue", "posts per second")
        simple("worker", v["jobs"], "limit_worker", "jobs per second")
        work, memory = _cache_load(v, 1)
        if work <= v["limit_cache"] and memory <= CACHE_GB:
            add("cache", 1, f"{divide(work, 'limit_cache', 'QPS')}, and {divide(memory, CACHE_GB, 'GB')}, so 1")
        else:
            work, memory = _cache_load(v, 2)
            n = max(2, math.ceil(work / v["limit_cache"]), math.ceil(memory / CACHE_GB))
            add("cache", n, f"Each feed is kept on two servers, so count each update twice: {divide(work, 'limit_cache', 'QPS')}, and {divide(memory, CACHE_GB, 'GB')}, so {show(n)}")
    elif with_cache:
        simple("cache", v["build_queries"], "limit_cache", "QPS")
    shards = int(v["shards_cache" if with_cache or not v["by_read"] else "shards_plain"])
    traffic = shard_load(v | {"time_key": 0.0, "post_key": 0.0}, 1, with_cache)
    fair = max(_shards(float(f"{x:.2g}") / limit) for x, limit in ((traffic, v["limit_database"]), (v["storage_gb"], v["server_gb"]))) == shards
    add("db", 1, f"{_short(traffic, fair)} ÷ {show(v['limit_database'])} QPS, and {_short(v['storage_gb'], fair)} ÷ {show(v['server_gb'])} GB, so {show(shards)} {'shard' if shards == 1 else 'shards'}", shards)
    return rows


def scenarios(v: dict[str, float], with_cache: bool) -> list[Scenario]:
    """Change one thing at a time, and size the design again by the same rule. Each lesson is built from what changed."""
    read, drawn = bool(v["by_read"]), with_cache
    with_cache = with_cache or bool(v["cache_needed"])
    now, found = _servers(sizing(v, with_cache)), []

    def grow(**by: float) -> dict[str, float]:
        return _derive(v | {name: v[name] * times for name, times in by.items()})

    def add(name: str, later: dict[str, float], explain) -> None:
        then = _servers(sizing(later, with_cache or bool(later["cache_needed"])))
        changed = {part for part in then if then[part] != now.get(part)}
        found.append(Scenario(name=name, lesson=" ".join(x for x in explain(changed, later) if x), rows=[
            Row(name=NAMES[part].capitalize(), now=now.get(part, "none"), then=then[part]) for part in NAMES if part in then]))

    def apps(changed: set) -> str:
        return "App servers are stateless, so you add more of them." if "app" in changed else "Your app servers still have room."

    def loads(changed: set, later: dict) -> list[str]:
        if read:
            new_cache = "cache" in changed and not with_cache
            return ["Every load builds a feed, so the work behind it also grows 10 times.", apps(changed),
                    "A cache in front of the database now saves shards." if new_cache else
                    f"{'Your cache' if drawn else 'The cache in our sizing'} answers most of the extra queries" + (", so it needs more servers." if "cache" in changed else ", and it still has room.") if with_cache else "",
                    "The cache misses need more shards." if "db" in changed and (with_cache or new_cache) else "The database needs more shards." if "db" in changed else "" if new_cache else "The database still has room.",
                    "At this size, fan-out on write is worth considering, because each load gets much cheaper." if not later["read_better"] and {"db", "cache"} & changed else ""]
        return ["The feeds are already prepared, so each load needs only a few lookups.", apps(changed),
                "The cache answers most of the extra reads, so it needs more servers." if "cache" in changed else "The cache has room for the extra reads.",
                "The cache misses need more shards." if "db" in changed else "The database still has room for the cache misses.",
                "The workers do nothing extra, because nobody posts more."]

    def posts(changed: set, later: dict) -> list[str]:
        shards = "More posts also need more storage, so the database needs more shards." if "db" in changed else "The database still has room for the extra posts."
        if read:
            return ["There are no feeds to update, so a new post is only one write.", shards, "App servers also handle these requests, so you add more of them." if "app" in changed else ""]
        both = [name for part, name in (("worker", "workers"), ("cache", "cache servers")) if part in changed]
        return ["Each new post must reach many feeds, so this is where fan-out on write costs most.",
                f"You need more {' and '.join(both)}." if both else "The workers and the cache still have room.", shards,
                "App servers also handle these requests, so you add more of them." if "app" in changed else ""]

    def followers(changed: set, later: dict) -> list[str]:
        if read:
            return ["There are no feeds to update, so a new post costs the same as before.",
                    "Our estimate stays the same, because it assumes a fixed number of queries for each load. In real life, users would also follow more accounts, so each load would read more and get slower."]
        both = [name for part, name in (("worker", "workers"), ("cache", "cache servers")) if part in changed]
        return ["The same number of posts must now reach 10 times as many feeds.", f"You need more {' and '.join(both)}." if both else "The workers and the cache still have room.",
                "Workers also look up more followers, so the database needs more shards." if "db" in changed else "",
                "Users send no extra requests, so the load balancers and app servers stay the same."]

    def longer(changed: set, later: dict) -> list[str]:
        return ["Only the database changes, because it has more posts to store." if "db" in changed else "Even the database still has room for the extra posts.",
                "Storage has no effect on QPS, and prepared feeds hold only recent posts." if not read else "Storage has no effect on QPS, so nothing else changes."]
    add("Feed loads grow 10 times", grow(loads_busy=10), loads)
    add("New posts grow 10 times, feed loads stay the same", grow(posts_busy=10, storage_gb=10), posts)
    add("Each account has 10 times more followers", grow(followers=10), followers)
    add("You keep posts 10 times longer", grow(storage_gb=10), longer)
    if v["target"] < 0.9999:
        add("The availability target rises to 99.99%", v | {"target": 0.9999}, lambda changed, later: [
            "The traffic is the same, so you don't need more capacity.",
            "99.99% allows only about 4 minutes of downtime a month, so failover must be fast and automatic.",
            "A second standby keeps you protected while a failed server is replaced. Both cost more."])
    return found


def test(built: FeedLesson, v: dict[str, float], counts: Counts) -> Tested:
    """Says what the design does and why. It never fails a learner over a small difference in a guess."""
    read, checks = bool(v["by_read"]), []
    parts = ["lb", "app", *([] if read else ["queue", "worker"]), "cache", "db"]
    have = {part: getattr(counts, part) for part in parts if getattr(counts, part)}
    if not read and len(have) < len(parts):
        raise ValueError("Fan-out on write needs a queue, workers and a cache.")

    def add(kind: str, say: str) -> None:
        checks.append(Check(kind=kind, say=say))

    def use(part: str, copies: int) -> tuple[float, float]:
        return load_on(v, part, copies)
    unit = {"queue": "posts a second", "worker": "jobs a second"}
    more = {"lb": "Add load balancers.", "app": "App servers are stateless, so you can add more of them.", "queue": "Add queue servers.",
            "worker": "New posts would reach feeds later and later, so add workers.", "cache": "Add cache servers."}
    each = shard_load(v, counts.shards, bool(counts.cache))
    full = {part: use(part, n)[0] / use(part, n)[1] for part, n in have.items() if part != "db"} | {"db": each / v["limit_database"]}
    # Without its cache, a design with prepared feeds must build each feed from the database.
    alone = shard_load(v | {"by_read": 1.0}, counts.shards, False) <= v["limit_database"] * ROUGH
    for part, share in full.items():
        if part == "cache" and share > ROUGH and read and alone:
            add("watch", f"Your cache gets about {rough(use(part, have[part])[0])} QPS and can handle about {rough(use(part, have[part])[1])}, so it is a bottleneck. Your database can handle the queries without it, but latency goes up. Add cache servers.")
        elif share > ROUGH and part == "db":
            load = f"The busiest shard gets about {rough(each)} QPS and handles about {rough(v['limit_database'])}." if counts.shards > 1 else f"About {rough(each)} QPS arrives, and yours can handle about {rough(v['limit_database'])}."
            fix = (("" if counts.cache or not read else "Add a cache. ") + f"Before you add shards, change your shard key to the author ID, because {'with a date, new posts and most reads go to the same shard' if v['time_key'] else 'with the post ID, each feed load asks every shard'}." if counts.shards == 1 and (v["time_key"] or v["post_key"] and read) else
                   "Your shard key is a date, so new posts and most reads go to the same shard. More shards don't help with that, so change the shard key." if v["time_key"] and counts.shards > 1 else
                   "Your shard key is the post ID, so finding one author's posts means asking every shard. Add a cache, change the shard key to the author ID, or use fan-out on write." if v["post_key"] and read and counts.shards > 1 and not counts.cache else
                   "Your shard key is the post ID, so finding one author's posts means asking every shard. Change the shard key to the author ID, or use fan-out on write." if v["post_key"] and read and counts.shards > 1 else
                   f"Each feed load needs about {show(v['queries_per_load'])} queries. {'Add more shards' if counts.cache else 'Add a cache or more shards'}, or use fan-out on write." if read else "Add shards to split both reads and writes.")
            add("breaks", f"The database is a bottleneck. {load} {fix}")
        elif share > ROUGH:
            arrives, handles = use(part, have[part])
            twice = " That counts each feed update twice, because each feed is kept on two servers." if part == "cache" and not read and have[part] > 1 else ""
            add("breaks", f"The {NAMES[part]} is a bottleneck: about {rough(arrives)} {unit.get(part, 'QPS')} {'arrive' if part in unit else 'arrives'}, and yours can handle about {rough(handles)}.{twice} {more[part]}")
        elif share > 1:
            add("watch", f"The {NAMES[part]} is right at its limit at peak. That is fine for a rough estimate, and a load test would tell you more.")
    if counts.shards > 1 and full["db"] <= ROUGH:
        if v["time_key"]:
            add("watch", "Your shard key is a date, so new posts and most reads go to the same shard. More shards add storage, but little capacity.")
        elif v["post_key"] and read:
            add("watch", "Your shard key is the post ID, so finding one author's posts means asking every shard. More shards add storage and write capacity, but no read capacity.")
    if not read:
        needs, room = _cache_load(v, have["cache"])[1], have["cache"] * CACHE_GB
        if needs > room:
            add("watch" if needs <= room * ROUGH else "breaks", f"The feeds need about {rough(needs)} GB of memory{', because each one is kept on two servers' if have['cache'] > 1 else ''}, and your cache holds about {rough(room)} GB. "
                + ("That is close enough for a rough estimate." if needs <= room * ROUGH else "Add cache servers."))
            full["memory"] = needs / room
    if all(share <= 1 for share in full.values()):
        add("works", f"It handles your peak traffic, about {rough(max(1, v['peak_total']))} QPS" + ("." if read else f", and about {rough(max(1, v['feed_updates']))} feed updates a second behind it."))
    single = [part for part, n in have.items() if n == 1]
    for part in single:
        if part == "cache":
            add("watch" if alone else "breaks", "You have only one cache server. If it fails, " + ("every load reads from the database. " if read else "the prepared feeds are lost, and every load builds a feed from the database. ")
                + ("Yours can handle that, but latency goes up." if alone else "That overloads it, so add a second one."))
        elif part == "db":
            add("breaks", "The database is a single point of failure, and the only place the posts are stored. If it fails, you go back to the last backup. Add a standby.")
        elif part == "queue":
            add("breaks", "The queue is a single point of failure. If it fails, new posts stop reaching feeds, and posts that were waiting in it may never reach them. Add a second one.")
        elif part == "worker":
            add("breaks", "You have only one worker. If it fails, posts are still saved and feeds still load, but new posts stop reaching them, and nobody sees an error. Add a second one.")
        else:
            add("breaks", f"The {NAMES[part]} is a single point of failure. If it fails, nothing works. Add a second one.")
    if all(share <= ROUGH for share in full.values()):
        for part, n in have.items():
            if part == "db" or n == 1:
                continue
            load, room = use(part, n - 1)
            lost = 1 - room / load
            if lost <= 0.02:
                continue
            if part == "cache" and alone:  # the database can build the feeds without it
                continue
            result = ("the database gets more queries than it can handle, so many loads fail" if part == "cache" and read else
                      "new posts reach feeds later and later until the peak ends" if part == "worker" else "some new posts don't reach feeds in time" if part == "queue" else
                      f"{'a few' if lost < 0.1 else f'about {max(1, round(lost * 10))} in 10'} {'cache requests' if part == 'cache' else 'requests'} fail")
            add("watch", f"If one {NAMES[part]}{' server' if part in ('cache', 'queue') else ''} fails at peak, the others can't carry all the work, and {result}. One more gives you that headroom.")
    single = [part for part in single if part != "cache" or not alone]
    if not single:
        add("works", "No single point of failure. If a primary database fails, requests that need it fail for a minute or two, until failover to the standby.")
    space, room = v["storage_gb"], v["server_gb"] * counts.shards
    add("works" if space <= room else "watch" if space <= room * ROUGH else "breaks",
        f"The posts need {'less than 1' if space < 1 else 'about ' + rough(space)} GB, and you have room for about {rough(room)} GB." + ("" if space <= room else " That is close enough for a rough estimate, but plan to add shards as posts grow." if space <= room * ROUGH else " Add shards for more storage."))
    if v["by_write"] and v["largest_seconds"] > 5 and not v["large_planned"]:
        add("watch", f"One post from your largest account needs {show(v['largest'])} feed updates. That alone would keep one cache server busy for about {rough(v['largest_seconds'])} seconds. You plan for this in step 7.")
    if not single and v["target"] >= 0.9999 and counts.db == 2:
        add("watch", "Your 99.99% target allows only about 4 minutes of downtime a month, and one failover can take 1 to 2 minutes. Automate failover and test it often. A second standby keeps you protected while a failed server is replaced.")
    return Tested(passed=all(c.kind != "breaks" for c in checks), checks=checks, scenarios=scenarios(v, bool(counts.cache)))


def _say(text: str, values: dict[str, float]) -> str:
    """Nobody needs "0.035 QPS", so a very small amount reads as 1."""
    return re.sub(r"(?<![\d.,])1 (new )?(feed|follower|job|post)s\b", r"1 \1\2", fill(text, {name: 1 if 0 < x < 1 else x for name, x in values.items()}))


def _item(item: Item, values: dict[str, float]) -> dict:
    found = next((x for x in item.instead if _applies(x.amount, values)), item)
    return {"text": item.text, "kind": found.kind, "note": _say(found.note, values)}


def _option(q: Question, option: Option, values: dict[str, float]) -> dict:
    found = next((x for x in option.instead if _applies(x.amount, values)), None)
    effect = " ".join([found.effect if found else option.effect, *(x.say for x in option.also if _applies(x.amount, values))])
    rows = [[need, _say(answer, values)] for need, answer in zip(q.compare, option.answers)] + ([["Choose it when", option.choose_when]] if q.compare else [])
    return {"text": option.text, "keep": option.keep, "fit": (found and found.fit) or option.fit, "effect": _say(effect, values), "rows": rows}


def view(built: FeedLesson, values: dict[str, float]) -> dict:
    """What these steps add to steps 4 and 5."""
    read, earlier = bool(values["by_read"]), practice_design.view(built.design, values)
    limits = {"lb": f"One handles {show(values['limit_load_balancer'])} QPS", "app": f"One handles {show(values['limit_service'])} QPS"}
    if not read:
        limits |= {"queue": f"One handles {show(values['limit_queue'])} posts a second",
                   "worker": f"One does {show(values['limit_worker'])} jobs a second. One job updates up to {JOB} feeds"}
    limits |= {"cache": f"One handles {show(values['limit_cache'])} QPS" + ("" if read else f". We assume that it holds {CACHE_GB} GB. With more than one, each feed is kept on two"),
               "db": "The total for each shard: one primary, and the rest are standbys",
               "shards": f"Each holds up to {show(values['server_gb'])} GB and handles {show(values['limit_database'])} QPS. 1 means no sharding"}
    if read:
        hint = (f"Building the feeds needs about {rough(max(1, values['build_queries']))} database QPS. If you add a cache, it gets all of these lookups. "
                f"With a cache hit rate of {CACHE_HIT:.0%}, the database still gets about {rough(max(1, values['build_queries'] * (1 - CACHE_HIT)))}.")
    else:
        hint = (f"Each post must reach about {show(values['followers'])} feeds, so at peak the workers do about {rough(max(1, values['jobs']))} jobs a second, "
                f"and the cache gets about {rough(max(1, values['cache_work']))} QPS. The feeds need about {packs.about(max(1, values['memory_gb']))} GB of memory.")
    return {"approved": approved(built) and earlier["approved"], "ready": 7,
            "questions": earlier["questions"] + [
                {"id": q.id, "section": q.section, "ask": _say(q.ask, values), "given": _say(" ".join([q.given, *(x.say for x in q.given_also if _applies(x.amount, values))]), values), "first": q.first, "experienced": q.experienced,
                 "options": sorted((_option(q, o, values) for o in q.options), key=lambda o: o["text"] if q.compare else "")} for q in built.steps.questions if _asked(q, values)],
            "parts": [_item(i, values) for i in built.steps.parts], "writes": [w.model_dump() for w in built.steps.writes],
            "sizes": {name: sizing(values, flag) for name, flag in (("plain", False), ("cache", True))}, "limits": limits,
            "hint": _say(f"Your peak is about {rough(max(1, values['peak_total']))} QPS. Divide it by the capacity of one app server, and round up. Then add a spare for redundancy. {hint} "
                    f"For the database, check storage too: about {rough(max(1, values['storage_gb']))} GB. Use the larger result.", values),
            "restart": _fanout(built).id, "shard_key": "author ID",
            "key_note": ("" if not values["key_hurts"] else "Our sizes assume that posts are sharded by author ID. " + (
                "You chose a date in step 4, so new posts and most reads go to the same shard." if values["time_key"] else
                "You chose the post ID in step 4. With fan-out on read, each feed load then asks every shard, so your test may still show a risk.") + " You can go back and change the shard key."), "so_far": "Feeds, photos and replication",
            "sized": "Work out what reaches each component at peak, divide it by what one server handles, and round up. " + (
                     "Users' requests reach the load balancers and app servers. Every load also costs the database several queries. " if read else
                     "Users' requests reach the load balancers and app servers. Each new post also needs one feed update for each follower, and those reach the workers and the cache. " +
                     ("We don't count the small extra work of adding posts from very large accounts. " if values["by_both"] else "")) +
                     "For the database" + ("" if read else " and the cache") + ", do the same with storage" + ("" if read else " or memory") + ", and use the larger result. Then add spares, so that one failure doesn't stop the system. "
                     "Our rule of thumb is one spare for every ten servers, and at least one. For a 99.99% target, we add a second standby. Yours can differ, and real teams load-test.",
            "unused": "We left the queue and workers out of this diagram, because you build each feed when it is opened. There are no feed updates to queue." if read else ""}


@cache
def _has_feed(problem_id: str) -> bool:
    return any(p.parent.name == problem_id for p in packs.CONTENT.glob("*/practice-feed.json"))  # a made-up name never reaches the disk


@cache
def feed_lesson(problem_id: str) -> FeedLesson:
    return FeedLesson(design=practice_design.design_lesson(problem_id),
                      steps=FeedSteps.model_validate_json((packs.CONTENT / problem_id / "practice-feed.json").read_text()))


def fingerprint(built: FeedLesson) -> str:
    part = {"steps": built.steps.model_dump(mode="json", exclude_defaults=True), "earlier": practice_design.fingerprint(built.design)}
    return hashlib.sha256(json.dumps(part, sort_keys=True).encode()).hexdigest()


def approved(built: FeedLesson) -> bool:
    return packs._approvals(built.steps.id).get("practice-feed", {}).get("fingerprint") == fingerprint(built)


def ready(problem_id: str) -> bool:
    return _has_feed(problem_id) and practice_design.ready(problem_id) and (os.environ.get("GUIDE_PREVIEW") == "1" or approved(feed_lesson(problem_id)))


WHEN = {"by_read": "they chose fan-out on read", "by_write": "they chose fan-out on write for every account", "by_both": "they chose both", "prepared": "feeds are prepared (fan-out on write, or both)",
        "read_close": "the queries are close to one database server's limit", "few_posts": "there is less than one new post a second", "read_simple": "one database server can build every feed", "immediate": "followers must see a post immediately", "1 - hot": "one shard can also handle the reads of a popular account",
        "full_copies": "their feeds store full copies", "other_key": "they chose another shard key than the author ID",
        "by_read * cache_needed": "they chose fan-out on read, and a cache saves shards", "2 - shards_needed": "the posts fit on one server"}


def review(built: FeedLesson) -> str:
    """Everything a learner may be told, for each way to fill a feed."""
    features = built.design.lesson.steps.features
    kinds = {"core": "Must have", "ours": "We include it", "extra": "Not needed yet", "poor": "Leave it out"}
    fits = {"ours": "Our choice", "fine": "Also fine", "possible": "Possible, but others fit better", "poor": "Poor fit here"}
    kept, options = _ours_kept(built), _fanout(built).options
    ours = known(built, {}, None, kept, {})

    def when(formula: str) -> str:
        words = WHEN.get(formula, formula)
        for i, f in enumerate(features):
            words = words.replace(f"prepared * kept_{i}", f'feeds are prepared, and they chose "{f.text}"').replace(f"kept_{i}", f'they chose "{f.text}"')
        return words
    lines = [f"# {built.design.lesson.pack.title}: steps 6 and 7", "",
             f"**Status: {'approved' if approved(built) else 'waiting for the owner'}.** Made by `python -m app.practice_feed review`. Change `practice-feed.json`, not this file.", "",
             "Shown with our own numbers. Lines starting with **If** replace the one above them. Lines starting with **Also if** are added to it.", ""]

    def question(q: Question) -> None:
        lines.extend([f"**{q.section}: {fill(q.ask, ours)}**" + (" (experienced only)" if q.experienced else "") + (f" Asked only if {when(q.only_if)}." if q.only_if else ""), ""])
        if q.given:
            lines.extend([fill(q.given, ours), *(f"**Also if** {when(x.amount)}: {fill(x.say, ours)}" for x in q.given_also), ""])
        lines.extend(["| Option | We say | Feedback |", "|---|---|---|"])
        for o in q.options:
            plain = _option(q, o.model_copy(update={"instead": [], "also": []}), ours)
            lines.append(f"| {o.text} | {fits[o.fit]} | {plain['effect']} |")
            lines.extend(f"| **If** {when(x.amount)} | {fits[x.fit or o.fit]} | {fill(x.effect, ours)} |" for x in o.instead)
            lines.extend(f"| **Also if** {when(x.amount)} | | {fill(x.say, ours)} |" for x in o.also)
        lines.append("")
        if q.compare:
            lines.extend(["| | " + " | ".join(o.text for o in q.options) + " |", "|---" * (len(q.options) + 1) + "|"])
            lines.extend(f"| **{need}** | " + " | ".join(fill(o.answers[i], ours) for o in q.options) + " |" for i, need in enumerate(q.compare))
            lines.extend(["| **Choose it when** | " + " | ".join(o.choose_when for o in q.options) + " |", ""])
    lines.append("## 6. High-level design: how feeds are filled")
    question(_fanout(built))
    lines += ["## 6. High-level design: which components does it need?", "| Item | We say | Feedback |", "|---|---|---|"]
    for i in built.steps.parts:
        lines.append(f"| {i.text} | {kinds[i.kind]} | {fill(i.note, ours)} |")
        lines += [f"| **If** {when(x.amount)} | {kinds[x.kind]} | {fill(x.note, ours)} |" for x in i.instead]
    lines += ["", "## 6. High-level design: how many of each?", "With our numbers. The learner's own counts are tested, whatever they are.", ""]
    for title, method, cached in (("Fan-out on write, or both", "both", True), ("Fan-out on read, with a cache", "read", True), ("Fan-out on read, without a cache", "read", False)):
        values = known(built, {}, None, kept, {"fanout": next(n for n, o in enumerate(options) if o.method == method)})
        rows = sizing(values, cached)
        lines += [f"**{title}**", "", "| Part | Working | Spares | Total |", "|---|---|---|---|",
                  *(f"| {r['name']} | {r['why']} | {r['spares']} | {r['copies']}{' for each shard' if r['shards'] > 1 else ''} |" for r in rows), ""]
        counts = Counts(**{"cache": 0} | {r["part"]: r["copies"] for r in rows}, shards=rows[-1]["shards"])
        lines += ["Its test says:", "", *(f"- {c.say}" for c in test(built, values, counts).checks), "",
                  "**What if**", "", *(f"- **{s.name}:** {s.lesson} ({', '.join(f'{r.name} {r.now} → {r.then}' for r in s.rows if r.now != r.then) or 'no change'})" for s in scenarios(values, cached)), ""]
    lines.append("## Questions")
    for q in built.steps.questions:
        if not q.first:
            question(q)
    lines += ["## Written answers (experienced only)"]
    for w in built.steps.writes:
        lines += [f"**{w.ask}**", "", *(f"- {g}" for g in w.good_answer), ""]
    return "\n".join(lines)


def main(args: list[str]) -> None:
    if len(args) != 2 or args[0] not in ("review", "approve"):
        raise SystemExit(__doc__)
    built, folder = feed_lesson(args[1]), packs.CONTENT / args[1]
    if args[0] == "approve":
        saved = packs._approvals(args[1]) | {"practice-feed": {"fingerprint": fingerprint(built), "date": date.today().isoformat()}}
        (folder / "approval.json").write_text(json.dumps(saved, indent=2) + "\n")
    (folder / "REVIEW-STEPS-6-7.md").write_text(review(built))
    print(f"{'Approved' if args[0] == 'approve' else 'Wrote'} steps 6 and 7 of {args[1]}.")


if __name__ == "__main__":
    main(sys.argv[1:])
