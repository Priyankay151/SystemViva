"""The end of step 6 and steps 8 to 10 for an app where one post reaches many feeds: following a request through the
learner's own design, then failures and growth, running it, security, and a recap. Approved separately:
    python -m app.practice_feed_run review twitter
    python -m app.practice_feed_run approve twitter     (only the owner runs this)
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

from . import packs, practice_feed
from .packs import ROUGH, Strict, rough, show, work_out
from .practice_design import Counts
from .practice_feed import NAMES, FeedLesson, Item, load_on, shard_load, sizing
from .practice_run import Also, Instead, Question, WriteStep, _applies, _full, _rate, _times
from .simulate import CACHE_HIT

PARTS = tuple(NAMES)
MANY = {"lb": "load balancers", "app": "app servers", "queue": "queue servers", "worker": "workers", "cache": "cache servers", "db": "database"}
ONE = {"lb": "load balancer", "app": "app server", "queue": "queue server", "worker": "worker", "cache": "cache server"}


class Hop(Strict):
    """One component that a request reaches. `load` is how much of this work gets that far."""
    at: Literal["lb", "app", "queue", "worker", "cache", "db"]
    ask: str
    says: str
    load: str | None = None
    unit: str = "QPS"
    only_if: str | None = None
    instead: list[Instead] = []
    also: list[Also] = []
    not_yet: dict[str, str] = {}  # what we say about another component that could look right here


class Walk(Strict):
    """One user action, followed through the learner's own design."""
    id: str
    name: str
    start: str
    experienced: bool = False
    only_if: str | None = None
    hops: list[Hop]
    end: str
    end_instead: list[Instead] = []
    end_also: list[Also] = []
    lesson: str
    lesson_instead: list[Instead] = []


class Source(Strict):
    title: str
    url: str


class RunSteps(Strict):
    id: str
    sources: list[Source]
    walks: list[Walk] = Field(min_length=1)
    questions: list[Question]
    watch: list[Item]
    protect: list[Item]
    writes: list[WriteStep]


class FeedRun(BaseModel):
    design: FeedLesson
    steps: RunSteps

    @model_validator(mode="after")
    def they_agree(self):
        wrong = []
        for n in range(3):
            values = ours(self, {"fanout": n})
            for q in self.steps.questions:
                if (q.only_if is None or _applies(q.only_if, values)) and [_option(o, values)["fit"] for o in q.options].count("ours") != 1:
                    wrong.append(f"{q.id}: exactly one option must be ours.")
                if q.fact == any(o.keep for o in q.options):
                    wrong.append(f"{q.id}: only a decision is kept beside the task.")
                for text in (q.ask, *(t for o in q.options for t in (o.effect, *(x.effect for x in o.instead), *(x.say for x in o.also)))):
                    _say(text, values)
            if len([q for q in self.steps.questions if q.id.startswith("grow") and (q.only_if is None or _applies(q.only_if, values))]) != 1:
                wrong.append("Growth needs one question about what to add first.")
            for w in self.steps.walks:
                for text in (w.start, w.end, w.lesson, *(x.effect for x in (*w.end_instead, *w.lesson_instead)), *(x.say for x in w.end_also),
                             *(t for h in w.hops for t in (h.ask, h.says, *(x.effect for x in h.instead), *(x.say for x in h.also), *h.not_yet.values()))):
                    _say(text, values)
        if wrong:
            raise ValueError(" ".join(dict.fromkeys(wrong)))
        return self


def limits(v: dict[str, float], counts: Counts) -> dict[str, float]:
    """How many times the peak traffic each component can take before it is full."""
    found = {}
    for part in PARTS:
        copies = getattr(counts, part)
        if part == "db":
            found[part] = v["limit_database"] / shard_load(v, counts.shards, bool(counts.cache))
        elif copies and not (v["by_read"] and part in ("queue", "worker")):
            load, room = load_on(v, part, copies)
            found[part] = room / load
    return found


def late_feeds(v: dict[str, float], counts: Counts) -> dict[str, float]:
    """If only new posts grow: how many times the peak each component takes before feeds fall behind."""
    updates, reads = load_on(v, "cache", counts.cache)[0] - 2 * v["loads_busy"], 2 * v["loads_busy"]
    still = shard_load(v, counts.shards, True) - shard_load(v | {"loads_busy": 0.0}, counts.shards, True)
    return {"worker": counts.worker * v["limit_worker"] / v["jobs"], "cache": max(0.0, (counts.cache * v["limit_cache"] - reads) / updates),
            "db": max(0.0, (v["limit_database"] - still) / shard_load(v | {"loads_busy": 0.0}, counts.shards, True))}


def _long(hours: float) -> str:
    minutes = hours * 60
    return "less than a minute" if minutes < 1 else f"about {packs.about(minutes)} minutes" if minutes < 90 else f"about {packs.about(hours)} hours"


def known(built: FeedRun, values: dict[str, float], counts: Counts | None, choices: dict[str, int]) -> dict:
    """Adds what follows from the design they drew. Without one, we use the design sized for their numbers."""
    if counts is None:
        rows = sizing(values, bool(values["cache_needed"]))
        counts = Counts(**{"cache": 0} | {r["part"]: r["copies"] for r in rows}, shards=rows[-1]["shards"])
    if values["by_read"]:
        counts = counts.model_copy(update={"queue": 0, "worker": 0})
    elif not (counts.queue and counts.worker and counts.cache):
        raise ValueError("Fan-out on write needs a queue, workers and a cache.")
    if values["leaderless"] and counts.db == 2:
        counts = counts.model_copy(update={"db": 3})  # step 7 tells them to plan for three copies
    values = practice_feed._derive(values | {"no_cache": float(not counts.cache)} | {k: values[k] * values["prepared"] for k in ("full_copies", "own_first", "removes_ids", "deletes_first")})
    room = {part: 1.0 if 1 / ROUGH <= times < 1 else times for part, times in limits(values, counts).items()}  # just over is still a guess
    alone = shard_load(values | {"by_read": 1.0}, counts.shards, False) <= values["limit_database"] * ROUGH
    left = counts.cache - 1
    survives = False
    if left > 0:
        load, can = load_on(values, "cache", left)
        survives = 1 - can / load <= 0.02  # the same rule as the design test in step 6
    down, prepared, per_server = 1 - values["target"], values["prepared"], values["storage_gb"] / counts.shards
    busiest = values["posts_busy"] / (1 if values["time_key"] else counts.shards)
    late = late_feeds(values, counts) if prepared else {}
    first = min(late, key=late.get, default=None)
    cold = values["build_queries"] * (1 - CACHE_HIT + CACHE_HIT / max(1, counts.cache)) / (1 - CACHE_HIT)  # the lost server's share misses
    photo = next(q for q in built.design.steps.questions if q.id == "photo").options
    shown = photo[choices["photo"]].text if 0 <= choices.get("photo", -1) < len(photo) else ""
    photos = values["photos_gb_day"] * 365
    words = {"restore": _long(per_server / 0.1 / 3600), "photos": f"about {rough(photos / 1000)} TB" if photos >= 1000 else f"about {rough(photos)} GB" if photos >= 1 else "less than 1 GB",
             "worker_full": "", "cache_full": "", "db_full": "",  # only used when feeds are prepared
             **{f"{part}_full": "is already full at your peak" if times < 1 else f"is full when posts reach about {packs.about(_times(times))} times your peak" for part, times in late.items()}}
    return values | {
        "words": words, **{f"late_{part}": float(part == first) for part in ("worker", "cache", "db")}, **{f"near_{part}": float(bool(late) and late[part] <= 1.3 * late[first]) for part in ("worker", "cache", "db")},
        "cold": float(values["by_read"] and shard_load(values | {"build_queries": cold}, counts.shards, True) > values["limit_database"] * ROUGH),
        "deletes_later": values["removes_ids"] - values["deletes_first"], "slow_large": float(values["largest_seconds"] > 5),
        "counts": counts, "limits": room, "room": _times(min(room.values())), "shards": float(counts.shards), "many_shards": float(counts.shards > 1),
        "cache_used": float(counts.cache > 0), "one_cache": float(counts.cache == 1), "cache_survives": float(survives), "db_alone": float(alone),
        "standby": float(counts.db > 1), "no_standby": float(counts.db == 1), "more_standbys": float(counts.db > 2),
        "copies": float(counts.db), "one_app": float(counts.app == 1), "app_spares": max(0, counts.app - math.ceil(values["peak_total"] / values["limit_service"])),
        "waits": float(not values["confirm_async"]), "merged": float(values["by_both"] or values["by_write"] and values["large_merged"]),
        "asks_all": float(bool(values["post_key"]) and values["by_read"] and counts.shards > 1), "one_date_shard": float(bool(values["time_key"]) and counts.shards > 1), "bad_key": float(bool(values["time_key"] or values["post_key"] and values["by_read"])),
        "updates_shown": values["feed_updates"], "missed": (values["build_queries"] if values["by_read"] else values["loads_busy"]) * (1 - CACHE_HIT),
        "hit_percent": round(CACHE_HIT * 100), "strict": float(values["target"] > 0.9995), "down": 30 * 24 * 60 * down, "one_in": round(1 / down),
        "at_risk": max(1, float(f"{busiest:.2g}")), "backlog": max(1, values["posts_busy"] * 600), 
        "years_full": values["server_gb"] * counts.shards / (values["storage_gb"] / values["years_kept"]), "servers": float(counts.lb + counts.app + counts.queue + counts.worker + counts.cache + counts.db * counts.shards),
        "has_cdn": float("CDN" in shown if shown else choices.get("cdn", 1) == 1), "has_files": float(choices.get("files", 1) == 1), "by_app": float("app servers" in shown)}


def ours(built: FeedRun, choices: dict[str, int] | None = None) -> dict:
    return known(built, practice_feed.known(built.design, {}, None, practice_feed._ours_kept(built.design), choices or {}), None, {})


def _say(text: str, values: dict) -> str:
    room = values["room"]
    act = ("Your design is already overloaded at peak, so add capacity now." if room < 1 / ROUGH else
           "Your design is at its limit at peak, so add capacity before traffic grows." if room < 1.1 else
           f"Add capacity before you reach {packs.about(room)} times your peak QPS, because your bottleneck is full at that point.")
    for name, words in {"act": act, **values["words"]}.items():
        text = text.replace(f"{{{name}}}", words)
    return practice_feed._say(text, {k: x for k, x in values.items() if isinstance(x, (int, float))})


def _words(text: str, instead: list[Instead], also: list[Also], values: dict) -> str:
    found = next((x.effect for x in instead if _applies(x.amount, values)), text)
    return _say(" ".join([found, *(x.say for x in also if _applies(x.amount, values))]), values)


def _option(option, values: dict) -> dict:
    found = next((x for x in option.instead if _applies(x.amount, values)), None)
    return {"text": option.text, "keep": option.keep, "fit": (found and found.fit) or option.fit, "effect": _words(option.effect, option.instead, option.also, values), "rows": []}


def _item(item: Item, values: dict) -> dict:
    found = next((x for x in item.instead if _applies(x.amount, values)), item)
    return {"text": item.text, "kind": found.kind, "note": _say(found.note, values)}


def _first_limit(values: dict) -> dict:
    """Which of their own components is full first. Worked out, so it is right for any design."""
    room, options = values["limits"], []
    least = min(room.values())
    for part, times in room.items():
        first, close = times <= least * 1.05, times <= least * 1.3  # with guesses, a close second isn't a mistake
        full = _full(times) if first or times >= 1 else "also overloaded at your peak traffic, but less than the first bottleneck"
        say = f"{full[0].upper()}{full[1:]}." + ("" if first or not close or times < 1 else " It comes just after the first bottleneck, and with rough numbers either could be first.")
        options.append({"text": f"The {MANY[part]}", "keep": None, "fit": "ours" if first else "fine" if close else "poor", "effect": say, "rows": []})
    return {"id": "first_limit", "section": "Failures and growth", "ask": "Posts and feed loads grow together. Which component in your design becomes the bottleneck first?",
            "fact": True, "experienced": False, "options": options}


def recap(values: dict) -> list[list[str]]:
    c, room, read = values["counts"], values["limits"], bool(values["by_read"])
    first = min(room, key=room.get)

    def many(n: int, part: str) -> str:
        return f"{show(n)} {ONE[part]}{'' if n == 1 else 's'}"
    servers = c.db * c.shards
    built = [many(getattr(c, part), part) for part in PARTS if part != "db" and getattr(c, part)] + [
        f"{show(servers)} database server{'' if servers == 1 else 's'}" + (f" ({show(c.shards)} shards, {show(c.db)} in each)" if c.shards > 1 else "")]
    method = ("You build each feed when it is opened (fan-out on read). Posts appear at once, but each load needs many queries." if read else
              "You update feeds when someone posts (fan-out on write). Loads are cheap, but each post causes many updates, and followers see it a few seconds later." +
              (" Posts from very large accounts are added when a feed is opened." if values["merged"] else ""))
    costs = [("The prepared feeds are copies, so a deleted post must be skipped on each load." if values["kept_3"] else "The prepared feeds are copies, and you must rebuild them if the cache is lost.") if not read else "",
             "There is no second copy of the database, so a failure can lose posts." if c.db == 1 else f"Cassandra keeps {c.db} copies of each post, so you pay for more servers." if values["leaderless"] else "The standby databases serve no traffic." if servers > 2 else "The standby database serves no traffic.",
             "New posts wait if the only standby fails, because replication is synchronous." if c.db == 2 and values["waits"] else "",
             f"One post from your largest account needs about {rough(values['largest'])} feed updates, which delays the posts behind it." if not read and not values["merged"] and values["slow_large"] else "",
             "A failure can lose the newest posts, because you confirm before a second server has them." if c.db > 1 and not values["waits"] else "",
             "Your shard key is the post ID, so each feed load asks every shard." if values["asks_all"] else "Your shard key is the created date, so new posts and most reads go to one shard." if values["one_date_shard"] else ""]
    full = values["years_full"]
    key_first = "Change the shard key to the author ID first. Then add shards." if values["bad_key"] else "Add more shards." if c.shards > 1 else "Shard the database by author ID."
    grow = {"lb": "Add more load balancers.", "app": "Add more app servers first. That is easy, because they are stateless.", "queue": "Add more queue servers.",
            "worker": "Add more workers first, and then check that the cache can take the extra updates.",
            "cache": "Add more cache servers first, and split the feeds across them." if not read else "Add more cache servers first."}.get(first) or (
            key_first if not read else "Add a cache first, because most reads are for recent posts." if not c.cache else key_first if values["bad_key"] else
            "Add more shards, because fan-out on write can't meet your target that followers see a post immediately." if values["immediate"] else "Consider fan-out on write, so that each load needs only a few lookups. Until then, add shards.")
    return [["How posts reach feeds", method],
            ["What you built", f"{', '.join(built)}. That is {show(int(values['servers']))} servers in all."],
            ["The trade-offs", " ".join(x for x in costs if x)],
            ["The bottleneck", f"The {MANY[first]}, {_full(room[first])}."],
            ["When storage runs out", f"After about {full:.1f} years, if new posts keep coming at the same rate." if full < 100 else "Not for more than 100 years."],
            ["What to do next as it grows", grow]]


def diagram(values: dict) -> dict:
    """The whole design, ready to draw. The page shows less of it to beginners."""
    c, v, read = values["counts"], values, bool(values["by_read"])

    def part(i: str, kind: str, name: str, copies: int, load: str, limit: str, does: str) -> dict:
        return {"id": i, "kind": kind, "name": name, "copies": copies, "shards": 1, "load": load, "handles": limit, "does": does}

    def each(limit: str, unit: str = "QPS") -> str:
        return f"One handles {show(v[limit])} {unit}"
    total = _rate(v["peak_total"])
    parts = [part("users", "traffic", "Users", 1, f"{total} QPS", "", "They create posts and load their feeds."),
             part("lb", "traffic", "Load balancer", c.lb, f"{total} QPS", each("limit_load_balancer"), "Spreads requests across the app servers, and stops sending traffic to one that fails." if c.app > 1 else "Passes every request to your only app server. With a second one, it could avoid a server that fails."),
             part("app", "compute", "App server", c.app, f"{total} QPS", each("limit_service"), "Saves new posts, and " + ("builds each feed when it is opened." if read else "returns prepared feeds.") + " It is stateless, so any server can handle any request.")]
    edges = [["users", "lb", total], ["lb", "app", total]]
    if not read:
        parts += [part("queue", "fast", "Queue", c.queue, f"{_rate(v['posts_busy'])} posts a second", each("limit_queue", "posts a second"), "Holds each new post until a worker is free." + (" You chose to confirm after that work, so the author still waits." if v["confirm_feeds"] else " The author doesn't wait for it.")),
                  part("worker", "compute", "Worker", c.worker, f"{_rate(v['jobs'])} jobs a second", f"One does {show(v['limit_worker'])} jobs a second", "Looks up the author's followers, and adds the post to their feeds." + (" It skips very large accounts." if v["merged"] else ""))]
        edges += [["app", "queue", _rate(v["posts_busy"]), "posts/s"], ["queue", "worker", _rate(v["jobs"]), "jobs/s"], ["worker", "cache", _rate(v["feed_updates"]), "updates/s"], ["worker", "db", _rate(v["jobs"]), "lookups/s"]]
    if c.cache:
        parts.append(part("cache", "fast", "Cache", c.cache, f"{_rate(load_on(v, 'cache', c.cache)[0])} QPS", each("limit_cache"),
                          "Keeps recent posts in memory, so most queries never reach the database." if read else "Holds the prepared feeds and recent posts in memory." + (" Each feed is kept on two servers, so each update is written twice." if c.cache > 1 else "")))
        edges.append(["app", "cache", _rate(v["build_queries"] if read else 2 * v["loads_busy"])])
    keeps = "Stores every post and follow durably."
    if c.db > 1 and v["leaderless"]:
        keeps += f" Cassandra has no primary. It keeps {c.db} copies, and " + ("a post is confirmed when one has it, so the newest posts can be lost." if v["confirm_async"] else "a post is confirmed when most of them have it.")
    elif c.db > 1:
        keeps += " Replication is synchronous: a post is confirmed only when a standby has it too." if v["waits"] else " A post is confirmed before the standby has it, so a failover can lose the newest posts."
    if c.shards > 1:
        keeps += " The shard key is the created date, so new posts and most reads go to one shard." if v["time_key"] else (" The shard key is the post ID" + (", so each feed load asks every shard." if read else ".")) if v["post_key"] else " The shard key is the author ID, so one author's posts are on one shard."
    parts.append(part("db", "data", "Database", c.db, f"{_rate(shard_load(v, c.shards, bool(c.cache)))} QPS", each("limit_database"), keeps) | {"shards": c.shards, "equal": bool(v["leaderless"])})
    edges.append(["app", "db", _rate(v["posts_busy"] + (v["missed"] if c.cache else v["build_queries"]))])
    if v["has_cdn"]:
        parts.append(part("cdn", "traffic", "CDN", 1, "", "", "Serves photos from a location near each user."))
        edges.append(["users", "cdn", ""])
    source = "cdn" if v["has_cdn"] else "app" if v["by_app"] else "users"
    if v["has_files"]:
        parts.append(part("files", "data", "Object storage", 1, "", "", "Stores the photos. Each post keeps only the photo's URL. " + ("Downloads go through the app servers." if v["by_app"] else ("Clients upload photos directly to it, not through the CDN." if v["has_cdn"] else "Clients upload photos here directly."))))
        edges.append([source, "files", ""])
    watches = "Tracks p95 feed latency, error rate" + ("" if read else ", the age of the oldest job in the queue") + " and server health, and pages an engineer when users are affected."
    return {"users": "post and read feeds", "parts": parts, "edges": edges, "helpers": [
        {"name": "Monitoring", "under": "app", "does": watches},
        {"name": "Backups", "under": "db", "does": "A full copy every day, and the change log as it is written. Together they can restore the data to just before a mistake." + (" Replication can't do that, because it copies mistakes too." if c.db > 1 else " This is your only other copy of the posts.") + " Test a restore regularly."}]}


def walks(built: FeedRun, values: dict) -> list[dict]:
    """Each action, one component at a time, through the design they drew and with their numbers."""
    def load(hop: Hop) -> str:
        if hop.load is None:
            return ""
        amount = work_out(hop.load, {k: x for k, x in values.items() if isinstance(x, (int, float))})
        said = "less than 1" if amount < 1 else f"about {rough(amount)}"
        return re.sub(r"\b1 (feed update|post|job)s\b", r"1 \1", f"{said} {hop.unit}")
    return [{"id": w.id, "name": w.name, "experienced": w.experienced, "start": _say(w.start, values), "end": _words(w.end, w.end_instead, w.end_also, values),
             "lesson": _words(w.lesson, w.lesson_instead, [], values),
             "hops": [{"at": h.at, "ask": h.ask, "says": _words(h.says, h.instead, h.also, values), "load": load(h), "not_yet": {part: _say(text, values) for part, text in h.not_yet.items() if getattr(values["counts"], part)}}
                      for h in w.hops if h.only_if is None or _applies(h.only_if, values)]}
            for w in built.steps.walks if w.only_if is None or _applies(w.only_if, values)]


def view(built: FeedRun, values: dict) -> dict:
    questions = []
    for q in built.steps.questions:
        if q.only_if is not None and not _applies(q.only_if, values):
            continue
        if q.id.startswith("grow"):
            questions.append(_first_limit(values))
        questions.append({"id": q.id, "section": q.section, "ask": _say(q.ask, values), "fact": q.fact, "experienced": q.experienced, "options": [_option(o, values) for o in q.options]})
    return {"approved": approved(built), "questions": questions, **{name: [_item(i, values) for i in getattr(built.steps, name)] for name in ("watch", "protect")},
            "writes": [w.model_dump() for w in built.steps.writes], "recap": recap(values), "diagram": diagram(values), "walks": walks(built, values)}


@cache
def _has_run(problem_id: str) -> bool:
    return any(p.parent.name == problem_id for p in packs.CONTENT.glob("*/practice-feed-run.json"))  # a made-up name never reaches the disk


@cache
def run_lesson(problem_id: str) -> FeedRun:
    return FeedRun(design=practice_feed.feed_lesson(problem_id), steps=RunSteps.model_validate_json((packs.CONTENT / problem_id / "practice-feed-run.json").read_text()))


def fingerprint(built: FeedRun) -> str:
    part = {"steps": built.steps.model_dump(mode="json", exclude_defaults=True), "earlier": practice_feed.fingerprint(built.design)}
    return hashlib.sha256(json.dumps(part, sort_keys=True).encode()).hexdigest()


def approved(built: FeedRun) -> bool:
    return packs._approvals(built.steps.id).get("practice-feed-run", {}).get("fingerprint") == fingerprint(built)


def ready(problem_id: str) -> bool:
    return _has_run(problem_id) and practice_feed.ready(problem_id) and (os.environ.get("GUIDE_PREVIEW") == "1" or approved(run_lesson(problem_id)))


WHEN = {**practice_feed.WHEN, "cache_used": "they use a cache", "1 - cache_used": "they have no cache", "one_app": "they have one app server", "standby": "they have a standby", "no_standby": "they have no standby",
        "more_standbys": "they have two or more standbys", "many_shards": "they use shards", "merged": "posts from very large accounts are added on load", "confirm_async": "they confirm before the standby has it",
        "confirm_feeds": "they confirm after every feed is updated", "asks_all": "they use shards by post ID, with fan-out on read", "one_date_shard": "they use shards by created date", "leaderless": "they chose a wide-column database",
        "own_first": "they add the post to the author's own feed first", "full_copies": "their feeds store full copies", "strict": "their target is 99.99%", "1 - app_spares": "they have no spare app server",
        "cache_survives": "the other cache servers can carry the load", "db_alone": "the database copes without a cache", "one_cache": "they have one cache server", "removes_ids": "they remove deleted posts from feeds", "1 - kept_3": "they left out deleting posts",
        "deletes_first": "they remove a deleted post from every feed first", "1 - deletes_first": "they don't remove a deleted post from every feed first", "waits": "they wait for the standby before confirming",
        "1 - full_copies": "their feeds store post IDs", "1 - db_alone": "the database can't cope without a cache", "bad_key": "their shard key spreads the work badly",
        "immediate": "followers must see a post immediately", "late_worker": "their workers are full first", "late_cache": "their cache is full first", "late_db": "their database is full first", "near_worker": "the workers are full at about the same time", "near_cache": "the cache is full at about the same time",
        "near_db": "the database is full at about the same time", "cold": "the lost server's share of lookups overloads the database", "deletes_later": "they remove deleted posts from feeds in the background", "slow_large": "the largest account causes very many updates",
        "has_files": "they use object storage", "has_cdn": "they use a CDN", "1 - has_cdn": "they use no CDN", "1 - leaderless": "they didn't choose a wide-column database", "1 - confirm_feeds": "they don't wait for every feed", "1 - by_read": "they chose fan-out on write, or both methods", "1 - one_app": "they have two or more app servers", "1 - confirm_async": "they wait for more than one copy",
        "prepared": "they chose fan-out on write, or both methods", "by_read": "they chose fan-out on read"}


def review(built: FeedRun) -> str:
    s, features = built.steps, built.design.design.lesson.steps.features
    cases = {o.method: ours(built, {"fanout": n}) for n, o in enumerate(practice_feed._fanout(built.design).options)}
    values = ours(built)
    choice = {"ours": "Our choice", "fine": "Also fine", "possible": "Possible, but others fit better", "poor": "Poor fit here"}
    fact = {"ours": "Right", "fine": "Close", "poor": "Not this one"}
    kinds = {"core": "Yes", "ours": "Yes", "extra": "Not needed", "poor": "Leave it out"}

    def when(formula: str) -> str:
        if formula in WHEN:
            return WHEN[formula]
        found = []
        for name in formula.split(" * "):
            name = name.strip("()")
            n = name.removeprefix("1 - ").removeprefix("kept_")
            words = WHEN.get(name) or (f'they {"left out" if name.startswith("1 - ") else "chose"} "{features[int(n)].text.rstrip(".")}"' if n.isdigit() else f"not: {WHEN[name.removeprefix('1 - ')]}" if name.startswith("1 - ") else name)
            found.append(words)
        return ", and ".join(found)

    def given(amount: str) -> dict:
        return values | ({"down": 30 * 24 * 60 * 0.0001} if amount == "strict" else {})

    def cell(text: str, instead, also) -> str:
        return " ".join([_say(text, values), *(f"**If** {when(x.amount)}, instead: {_say(x.effect, values)}" for x in instead), *(f"**If** {when(x.amount)}: {_say(x.say, values)}" for x in also)])
    lines = [f"# {built.design.design.lesson.pack.title}: following a request, and steps 8 to 10", "",
             f"**Status: {'approved' if approved(built) else 'waiting for the owner'}.** Made by `python -m app.practice_feed_run review`. Change `practice-feed-run.json`, not this file.", "",
             "Shown with our own numbers and design. Lines starting with **If** apply when the learner decided something different.", "",
             "## 6. Trace a request (the end of High-level design)", "The learner chooses the next component each time, in their own design. After the first request, we fill in the load balancer and app server.", ""]
    for w in s.walks:
        lines += [f"**Trace {w.name}**{' (experienced only)' if w.experienced else ''}{f' (only if {when(w.only_if)})' if w.only_if else ''}: {_say(w.start, values)}", "", "| Component | We ask | We say | If they choose another |", "|---|---|---|---|"]
        for h in w.hops:
            lines.append(f"| {NAMES[h.at].capitalize()}{f' (only if {when(h.only_if)})' if h.only_if else ''} | {h.ask} | {cell(h.says, h.instead, h.also)} | {' '.join(f'{NAMES[p].capitalize()}: {_say(t, values)}' for p, t in h.not_yet.items())} |")
        lines += ["", f"At the end: {cell(w.end, w.end_instead, w.end_also)}", "", f"What it teaches: {cell(w.lesson, w.lesson_instead, [])}", ""]
    for number, section in enumerate(("Failures and growth", "Running it", "Security and constraints"), 8):
        lines += [f"## {number}. {section}", ""]
        for title, items in ((("Which metrics would you monitor?", s.watch),) if number == 9 else (("Which other security measures would you include? (experienced only)", s.protect),) if number == 10 else ()):
            lines += [f"**{title}**", "", "| Item | We say | Feedback |", "|---|---|---|"]
            for i in items:
                lines += [f"| {i.text} | {kinds[i.kind]} | {_say(i.note, values)} |", *(f"| **If** {when(x.amount)} | {kinds[x.kind]} | {_say(x.note, values)} |" for x in i.instead)]
            lines.append("")
        for q in (q for q in s.questions if q.section == section):
            if q.id == next(x.id for x in s.questions if x.id.startswith("grow")):
                for name, case in cases.items():
                    first = _first_limit(case)
                    lines += [f"**{first['ask']}** (worked out from their own design. This is ours for fan-out on {name})".replace("on both", "on write, except for very large accounts"), "", "| Option | We say | Feedback |", "|---|---|---|",
                              *(f"| {o['text']} | {fact[o['fit']]} | {o['effect']} |" for o in first["options"]), ""]
            says = fact if q.fact else choice
            lines += [f"**{_say(q.ask, values)}**" + (" (experienced only)" if q.experienced else "") + (f" (only if {when(q.only_if)})" if q.only_if else ""), "", "| Option | We say | Feedback |", "|---|---|---|"]
            for o in q.options:
                lines += [f"| {o.text} | {says[o.fit]} | {_say(o.effect, values)} |", *(f"| **If** {when(x.amount)} | {says[x.fit or o.fit]} | {_say(x.effect, given(x.amount))} |" for x in o.instead),
                          *(f"| **If** {when(x.amount)}, we add | | {_say(x.say, values)} |" for x in o.also)]
            lines.append("")
        for w in (w for w in s.writes if w.section == section):
            lines += [f"**{w.ask}** (experienced only)", "", *(f"- {g}" for g in w.good_answer), ""]
    lines += ["## Sources", *(f"- [{x.title}]({x.url})" for x in s.sources), "", "## Recap", "Worked out from their own design.", ""]
    for name in ("both", "read"):
        lines += [f"With ours, and fan-out on {name}:".replace("fan-out on both", "both methods"), "", *(f"- **{a}:** {b}" for a, b in recap(cases[name])), ""]
    return "\n".join([*lines, "It also lists every choice they made that we call a poor fit, so they can go back and change it."]) + "\n"


def main(args: list[str]) -> None:
    if len(args) != 2 or args[0] not in ("review", "approve"):
        raise SystemExit(__doc__)
    built, folder = run_lesson(args[1]), packs.CONTENT / args[1]
    if args[0] == "approve":
        saved = packs._approvals(args[1]) | {"practice-feed-run": {"fingerprint": fingerprint(built), "date": date.today().isoformat()}}
        (folder / "approval.json").write_text(json.dumps(saved, indent=2) + "\n")
    (folder / "REVIEW-STEPS-8-10.md").write_text(review(built))
    print(f"{'Approved' if args[0] == 'approve' else 'Wrote'} steps 8 to 10 of {args[1]}.")


if __name__ == "__main__":
    main(sys.argv[1:])
