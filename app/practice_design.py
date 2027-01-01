"""Steps 4 to 7: data, API calls, the design and its choices, all following the learner's earlier decisions.

The learner's design is tested by our simulator with their own numbers, and compared with one sized by the same rules.
These steps are approved separately from the first three:
    python -m app.practice_design review url-shortener
    python -m app.practice_design approve url-shortener     (only the owner runs this)
"""
import hashlib
import json
import math
import os
import sys
from datetime import date
from functools import cache
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from . import packs, practice
from .attacks import HOLDS
from .graph import Edge, Graph, Node
from .packs import ROUGH, Strict, fill, rough, show, work_out
from .practice import Lesson, Write
from .problems import PROBLEMS
from .simulate import CAPACITY, simulate

Fit = Literal["ours", "fine", "possible", "poor"]
Kind = Literal["core", "ours", "extra", "poor"]
Section = Literal["Data model", "API calls", "High-level design", "Choices"]
FITS = {"our choice": "ours", "also right": "fine", "possible": "possible", "wrong here": "poor"}
NAMES = {"lb": "load balancer", "app": "app server", "cache": "cache", "db": "database"}


class Change(Strict):
    """What we say instead when the learner's numbers or features make `amount` larger than `limit`."""
    amount: str
    limit: str
    fit: Fit
    effect: str


class ItemChange(Strict):
    amount: str
    limit: str
    kind: Kind
    note: str


class Item(Strict):
    text: str
    kind: Kind
    note: str
    change: ItemChange | None


class Option(Strict):
    text: str
    keep: str
    effect: str
    fit: Fit
    change: Change | None


class Question(Strict):
    id: str
    section: Section
    ask: str
    options: list[Option] = Field(min_length=3, max_length=3)
    experienced: bool  # only experienced learners are asked
    only_if: str | None  # asked only when this is more than 0


class DecisionQuestion(Strict):
    """A choice that is already compared in the pack. `swaps` put the learner's numbers into the pack's own words."""
    id: str
    question: str
    experienced: bool
    only_if: str | None
    keep: list[str]
    swaps: list[tuple[str, str]]
    changes: dict[str, Change]


class WriteStep(Write):
    id: str
    section: Section


class DesignSteps(Strict):
    """Without `parts`, only steps 4 and 5 are written: the data and the API calls."""
    id: str
    record: str = "URL record"
    fields: list[Item]
    parts: list[Item]
    questions: list[Question]
    decisions: list[DecisionQuestion]
    writes: list[WriteStep]


class Counts(BaseModel):
    lb: int = Field(ge=1, le=10_000_000)
    app: int = Field(ge=1, le=10_000_000)
    cache: int = Field(ge=0, le=10_000_000)  # 0 means there is no cache
    queue: int = Field(default=0, ge=0, le=10_000_000)  # only where work happens after a write; see practice_feed.py
    worker: int = Field(default=0, ge=0, le=10_000_000)
    db: int = Field(ge=1, le=10)
    shards: int = Field(ge=1, le=10_000_000)


class Check(BaseModel):
    kind: Literal["works", "watch", "breaks"]  # "watch" is a trade-off to know about, not a mistake
    say: str


class Row(BaseModel):
    name: str
    now: str
    then: str


class Scenario(BaseModel):
    """One thing changes. The rows show which components it affects, and which it leaves alone."""
    name: str
    lesson: str
    rows: list[Row]


class Tested(BaseModel):
    passed: bool  # nothing clearly breaks. The learner can always go on
    checks: list[Check]
    scenarios: list[Scenario]


class DesignLesson(BaseModel):
    lesson: Lesson
    steps: DesignSteps

    @model_validator(mode="after")
    def they_agree(self):
        d, wrong = self.lesson.pack.designs, []
        ours = known(self, {}, None, [i for i, f in enumerate(self.lesson.steps.features) if f.kind != "extra"])
        for q in self.steps.questions:
            if [_option(o, ours)["fit"] for o in q.options].count("ours") != 1:
                wrong.append(f"{q.id}: exactly one option must be ours.")
        if not self.steps.parts:
            if self.steps.decisions or self.steps.writes or any(q.section not in ("Data model", "API calls") for q in self.steps.questions):
                wrong.append("Steps 6 and 7 need the components first.")
            if wrong:
                raise ValueError(" ".join(wrong))
            view(self, ours)
            view(self, ours | {f"kept_{i}": 1.0 - ours[f"kept_{i}"] for i in range(len(self.lesson.steps.features))})  # the other wording too
            return self
        compared = {c.question: c for c in d.decisions}
        for q in self.steps.decisions:
            c = compared.get(q.question)
            if not c or not c.options:
                wrong.append(f"{q.id}: the pack doesn't compare options for this.")
                continue
            if len(q.keep) != len(c.options) or not set(q.changes) <= {o.name for o in c.options}:
                wrong.append(f"{q.id}: the options don't match the pack.")
            text = json.dumps([o.model_dump() for o in c.options], ensure_ascii=False)
            for old, new in q.swaps:
                if old not in text or fill(new, ours) != old:
                    wrong.append(f"{q.id}: '{new}' doesn't say what the pack says.")
            if any(_over(x, ours) for x in q.changes.values()):
                wrong.append(f"{q.id}: with our numbers, the pack's own answer must stand.")
        graph = d.reference.graph
        drawn = {n.id: n.replicas for n in graph.nodes if n.type != "client"}
        if {r["part"]: r["copies"] for r in sizing(self, ours, False)} != drawn or ours["cache_needed"]:
            wrong.append("Sized with our numbers, the design must be the pack's own.")
        if wrong:
            raise ValueError(" ".join(wrong))
        for change in [x.change for x in (*self.steps.fields, *self.steps.parts, *(o for q in self.steps.questions for o in q.options)) if x.change]:
            fill(change.note if isinstance(change, ItemChange) else change.effect, ours)
        for q in self.steps.decisions:
            for change in q.changes.values():
                fill(change.effect, ours)
        view(self, ours)
        return self


def _over(rule: Change | ItemChange, values: dict[str, float]) -> bool:
    return work_out(rule.amount, values) > work_out(rule.limit, values)


def known(built: DesignLesson, assumptions: dict[str, float], target: float | None, kept: list[int]) -> dict[str, float]:
    """Every number these steps may use, from what the learner decided earlier."""
    allowed = {o.sets["target"] for g in built.lesson.steps.goals for o in g.options if "target" in o.sets}
    if target is not None and target not in allowed:
        raise ValueError("Choose one of the availability targets.")
    values = practice.values_for(built.lesson, assumptions)
    if target is not None:
        values["target"] = target
    values |= {f"kept_{i}": float(i in kept) for i in range(len(built.lesson.steps.features))}
    return _derive(values) if built.steps.parts else values


def _shards(amount: float) -> int:
    """Sharding is a big step, so a guess that is just over one server's limit isn't a reason for it."""
    return 1 if amount <= ROUGH else math.ceil(amount)


def _derive(values: dict[str, float]) -> dict[str, float]:
    """What follows from the traffic and storage. Also used to ask "what if there were ten times more?"."""
    total = values["creates_busy"] + values["opens_busy"]
    space = _shards(values["storage_gb"] * values["index_factor"] / values["server_gb"])
    plain = max(space, _shards(total / values["limit_database"]))
    missed = values["creates_busy"] + values["opens_busy"] * (1 - values["hit_share"])
    helped = max(space, _shards(missed / values["limit_database"]))
    symbols = next(n for n in range(1, 50) if ROUGH * values["letters"] ** n >= 100 * values["links_total"])
    return values | {
        "total_busy": total, "missed_busy": missed, "shards_plain": plain, "shards_cache": helped,
        "cache_needed": float(helped < plain), "shards_needed": min(helped, plain),  # a cache earns its place by saving shards
        "creates_round": max(1, round(values["creates_busy"])), "at_risk": math.ceil(values["creates_busy"] * values["delay_seconds"]),
        "code_symbols": max(values["code_length"], symbols),
        "counter_symbols": next(n for n in range(1, 50) if values["letters"] ** n >= values["links_total"])}


def shard_key(built: DesignLesson, choices: dict[str, int]) -> dict[str, float]:
    """What their shard key does. `other_key`: a read doesn't carry it, so every read must ask every shard.
    `time_key`: it is a date, so all new writes also go to the same shard."""
    options, chosen = next(q for q in built.steps.questions if q.id == "split").options, choices.get("split", -1)
    text, other = (options[chosen].text.lower(), options[chosen].fit != "ours") if 0 <= chosen < len(options) else ("", False)
    return {"other_key": float(other), "time_key": float(other and any(word in text for word in ("month", "date", "time", "day")))}


def shard_load(values: dict[str, float], shards: float, with_cache: bool) -> float:
    """The peak QPS on the busiest shard. Used by every step, so they can't disagree."""
    reads = values["opens_busy"] * (1 - values["hit_share"] if with_cache else 1)
    return values["creates_busy"] / (1 if values.get("time_key") else shards) + reads / (1 if values.get("other_key") else shards)


def needs(values: dict[str, float], with_cache: bool) -> dict[str, int]:
    """How many must be running at the busiest time. A database shard needs one main copy."""
    found = {"lb": math.ceil(values["total_busy"] / values["limit_load_balancer"]), "app": math.ceil(values["total_busy"] / values["limit_service"])}
    if with_cache:
        found["cache"] = math.ceil(values["total_busy"] / values["limit_cache"])  # creates reach it too, as in the simulator
    return found | {"db": 1}


def sizing(built: DesignLesson, values: dict[str, float], with_cache: bool) -> list[dict]:
    """Our own answer: enough for the peak, plus one spare for every ten servers. A 99.99% target adds a second standby."""
    need = needs(values, with_cache)
    spares = {part: packs.spares_for(n, values["target"], part == "db") for part, n in need.items()}
    shards = int(values["shards_cache" if with_cache else "shards_plain"])
    by_traffic = values["missed_busy" if with_cache else "total_busy"]
    space = values["storage_gb"] * values["index_factor"]
    amount = {"lb": (values["total_busy"], "limit_load_balancer"), "app": (values["total_busy"], "limit_service"),
              "cache": (values["total_busy"], "limit_cache")}
    rows = []
    for part, n in need.items():
        if part == "db":
            fair = max(_shards(float(f"{x:.2g}") / limit) for x, limit in ((by_traffic, values["limit_database"]), (space, values["server_gb"]))) == shards
            say = rough if fair else lambda x: show(round(x))  # rounded, unless the division would then look wrong
            why = (f"{say(by_traffic)} ÷ {show(values['limit_database'])} QPS, and {say(space)} ÷ {show(values['server_gb'])} GB, "
                   f"so {show(shards)} {'shard' if shards == 1 else 'shards'}")
        else:
            why = f"{show(round(amount[part][0]))} ÷ {show(values[amount[part][1]])} QPS, so {show(n)}"
            if math.ceil(float(f"{amount[part][0]:.2g}") / values[amount[part][1]]) == n:  # rounded, unless that would look wrong
                why = f"{rough(amount[part][0])} ÷ {show(values[amount[part][1]])} QPS, so {show(n)}"
        rows.append({"part": part, "name": NAMES[part].capitalize(), "why": why, "spares": spares[part], "copies": n + spares[part],
                     "shards": shards if part == "db" else 1})
    return rows


def _graph(counts: Counts) -> Graph:
    """The learner's design. Sizes are already checked, so very large ones skip the drawing's own limit of 50."""
    def node(i: str, kind: str, copies: int, shards: int = 1) -> Node:
        return Node.model_construct(id=i, type=kind, label=NAMES.get(i, "users").capitalize(), replicas=copies, shards=shards, standby=i == "db")
    nodes = [node("users", "client", 1), node("lb", "load_balancer", counts.lb), node("app", "service", counts.app), node("db", "database", counts.db, counts.shards)]
    edges = [("users", "lb"), ("lb", "app"), ("app", "db")]
    if counts.cache:
        nodes.append(node("cache", "cache", counts.cache))
        edges.append(("app", "cache"))
    return Graph.model_construct(nodes=nodes, edges=[Edge(source=a, target=b) for a, b in edges])


def _servers(rows: list[dict]) -> dict[str, str]:
    found = {}
    for r in rows:
        each = f"{rough(r['copies'])} server{'' if r['copies'] == 1 else 's'}"
        found[r["part"]] = each if r["shards"] == 1 else f"{rough(r['shards'])} shards, {each} each"
    return found


def scenarios(built: DesignLesson, values: dict[str, float], with_cache: bool) -> list[Scenario]:
    """Change one thing at a time, and size the design again by the same rule. Each lesson is built from what changed."""
    grow = lambda **by: _derive(values | {name: values[name] * times for name, times in by.items()})
    drawn, with_cache = with_cache, with_cache or bool(values["cache_needed"])
    now, found = _servers(sizing(built, values, with_cache)), []

    def add(name: str, later: dict[str, float], explain) -> None:
        then = _servers(sizing(built, later, with_cache or bool(later["cache_needed"])))
        changed = {part for part in then if then[part] != now.get(part)}
        found.append(Scenario(name=name, lesson=" ".join(x for x in explain(changed, later) if x), rows=[
            Row(name=NAMES[part].capitalize(), now=now.get(part, "none"), then=then[part]) for part in NAMES if part in then]))

    def reads(changed: set, later: dict) -> list[str]:
        new_cache = "cache" in changed and not with_cache
        return ["More reads mean more work for the app servers and the database.",
                "App servers are stateless, so you add more of them." if "app" in changed else "Your app servers still have room.",
                "The database is harder to scale, so add a cache first to absorb most reads." if new_cache else
                ("Your cache absorbs" if drawn else "The cache in our sizing absorbs") + " most of the extra reads." if with_cache else "",
                "What the cache misses still needs more shards." if "db" in changed and (new_cache or with_cache) else
                "The database needs more shards." if "db" in changed else "" if new_cache or with_cache else "The database still has room, so you don't need a cache yet."]

    def writes(changed: set, later: dict) -> list[str]:
        shards = later["shards_cache" if with_cache or later["cache_needed"] else "shards_plain"]
        cause = ("storage" if _shards(later["storage_gb"] * later["index_factor"] / later["server_gb"]) >= shards else
                 "write QPS" if _shards(later["creates_busy"] / later["limit_database"]) >= shards else "the total of reads and writes")
        return ["More writes mean more load on the primary and more data to store.",
                "A cache doesn't reduce either, but it takes reads away, which leaves the database more room for writes." if "cache" in changed and not with_cache else "A cache reduces neither.",
                f"Sharding helps with both, and here {cause} is the main reason for it." if "db" in changed else
                "" if "cache" in changed and not with_cache else "The database still has room for both.",
                "The app servers handle these requests too, so you add more of them." if "app" in changed else "",
                "In real life, more URLs usually bring more reads too, so combine this with the first case."]

    def longer(changed: set, later: dict) -> list[str]:
        return ["Only the database changes, because it has more data to store." if "db" in changed else "Even the database still has room for the extra data.",
                "Storage has no effect on QPS, so the load balancers and app servers stay the same."]

    add("Read traffic grows 10 times", grow(opens_busy=10), reads)
    add("Writes grow 10 times, reads stay the same", grow(creates_busy=10, storage_gb=10, links_total=10), writes)
    add("You keep data 10 times longer", grow(storage_gb=10, links_total=10), longer)
    if values["target"] < 0.9999:
        add("The availability target rises to 99.99%", values | {"target": 0.9999}, lambda changed, later: [
            "The traffic is the same, so you don't need more capacity.",
            "99.99% allows only about 4 minutes of downtime a month, so failover must be fast and automatic.",
            "A second standby keeps you protected while a failed server is replaced. Both cost more."])
    return found


def test(built: DesignLesson, values: dict[str, float], counts: Counts) -> Tested:
    """Says what the design does and why. It never fails a learner over a small difference in a guess."""
    if not built.steps.parts:
        raise ValueError("This step isn't ready yet.")
    graph, checks = _graph(counts), []

    def add(kind: str, say: str) -> None:
        checks.append(Check(kind=kind, say=say))
    have = {k: v for k, v in counts.model_dump().items() if k in NAMES and v}
    actions = [a.model_copy(update={"rps": values["creates_busy" if a.writes else "opens_busy"]}) for a in PROBLEMS[built.steps.id].actions]
    normal, more = simulate(graph, actions), {
        "lb": "Add load balancers.", "app": "App servers are stateless, so you can add more of them.", "cache": "Add cache servers.",
        "db": "A cache takes reads away from it, and sharding splits both reads and writes." if not counts.cache else "You already have a cache, so sharding is the next step."}
    if values.get("other_key"):  # one shard now, but this is the advice for adding more
        more["db"] = ("A cache takes reads away from it. " if not counts.cache else "You already have a cache, so sharding is the next step. ") + "Before you shard, change the shard key to the short code, or each read asks every shard."
    full = {part: node.load / node.capacity for part, node in normal.nodes.items() if part in have and node.capacity}
    all_shards = bool(values.get("other_key")) and counts.shards > 1
    if all_shards:
        each = shard_load(values, counts.shards, 0 < values["total_busy"] <= counts.cache * values["limit_cache"])  # an overloaded cache absorbs nothing
        full["db"] = each / values["limit_database"]
    for part, share in full.items():
        if part == "db" and all_shards and share > ROUGH:
            load, reads = f"gets about {rough(each)} QPS and handles about {rough(values['limit_database'])}.", each - values["creates_busy"] / counts.shards
            if values.get("time_key"):
                add("breaks", f"One shard is a bottleneck. Your shard key is a date, so all new writes go to the same shard, and each read asks every shard. The busiest shard {load} More shards don't help with either, so change the shard key.")
            elif reads > values["limit_database"] * ROUGH:
                add("breaks", f"Every shard is a bottleneck. Your shard key isn't the short code, so each read asks every shard. One shard {load} More shards don't reduce the reads, so change the shard key.")
            else:
                add("breaks", f"Every shard is a bottleneck. One shard {load} Your shard key isn't the short code, so more shards split only the writes. Add shards, or change the shard key so that the reads are split too.")
        elif share > ROUGH:
            add("breaks", f"The {NAMES[part]} is a bottleneck: about {rough(normal.nodes[part].load)} QPS arrives, and yours can handle about {rough(normal.nodes[part].capacity)}. {more[part]}")
        elif share > 1:
            add("watch", f"The {NAMES[part]} is right at its limit at peak. That is fine for a rough estimate, and a load test would tell you more.")
    if all_shards and full["db"] <= ROUGH:
        add("watch", "Your shard key isn't the short code, so each read asks every shard. " + ("It is also a date, so all new writes go to the same shard. More shards add storage, but no capacity for reads or new writes." if values.get("time_key") else "More shards add storage and write capacity, but no read capacity."))
    if all(share <= 1 for share in full.values()):
        add("works", f"It handles your peak traffic, about {rough(max(1, values['total_busy']))} QPS.")
    single = [part for part in have if have[part] == 1]
    database_copes = shard_load(values, counts.shards, False) <= values["limit_database"] * ROUGH
    for part in single:
        if part == "cache":
            add("watch" if database_copes else "breaks", "You have only one cache server. If it fails, all the reads go to the database. " +
                ("Yours can handle them, but latency goes up." if database_copes else "That overloads it, so add a second one."))
        elif part == "db":
            add("breaks", "The database is a single point of failure, and the only place the data is stored. If it fails, you go back to the last backup. Add a standby.")
        else:
            add("breaks", f"The {NAMES[part]} is a single point of failure. If it fails, nothing works. Add a second one.")
    if all(share <= ROUGH for share in full.values()):
        for part in have:
            rate = simulate(graph, actions, killed=[part]).success_rate
            if part not in single and rate < min(HOLDS, normal.success_rate - 0.02):
                add("watch", f"If one {NAMES[part]} fails at peak, the others can't carry all the traffic, and {'a few' if rate > 0.9 else f'about {round((1 - rate) * 10)} in 10'} requests fail. One more server gives you that headroom.")
    single = [part for part in single if part != "cache" or not database_copes]
    if not single:
        add("works", "No single point of failure. If a primary database fails, requests fail for a minute or two, until failover to the standby.")
    space, room = values["storage_gb"] * values["index_factor"], values["server_gb"] * counts.shards
    add("works" if space <= room else "watch" if space <= room * ROUGH else "breaks",
        f"The data needs {'less than 1' if space < 1 else 'about ' + rough(space)} GB with indexes, and you have room for about {rough(room)} GB." + ("" if space <= room else " That is close enough for a rough estimate, but plan to shard as the data grows." if space <= room * ROUGH else " Shard the database to add storage."))
    if not single and values["target"] >= 0.9999 and counts.db == 2:
        add("watch", "Your 99.99% target allows only about 4 minutes of downtime a month, and one failover can take 1 to 2 minutes. Automate failover and test it often. A second standby keeps you protected while a failed server is replaced.")
    return Tested(passed=all(c.kind != "breaks" for c in checks), checks=checks, scenarios=scenarios(built, values, bool(counts.cache)))


def _item(item: Item, values: dict[str, float]) -> dict:
    changed = item.change and _over(item.change, values)
    return {"text": item.text, "kind": item.change.kind if changed else item.kind, "note": fill(item.change.note if changed else item.note, values)}


def _option(option: Option, values: dict[str, float]) -> dict:
    changed = option.change and _over(option.change, values)
    # {code} is part of an address here, not a number.
    effect = (option.change.effect if changed else option.effect).replace("{code}", "\0")
    return {"text": option.text, "keep": option.keep, "fit": option.change.fit if changed else option.fit,
            "effect": fill(effect, values).replace("\0", "{code}"), "rows": []}


def _asked(only_if: str | None, values: dict[str, float]) -> bool:
    return only_if is None or work_out(only_if, values) > 0


def view(built: DesignLesson, values: dict[str, float]) -> dict:
    s, compared = built.steps, {c.question: c for c in built.lesson.pack.designs.decisions} if built.steps.decisions else {}
    questions = [{"id": q.id, "section": q.section, "ask": fill(q.ask, values), "experienced": q.experienced, "options": [_option(o, values) for o in q.options]}
                 for q in s.questions if _asked(q.only_if, values)]
    for q in s.decisions:
        if not _asked(q.only_if, values):
            continue
        c, options = compared[q.question], []

        def words(text: str) -> str:
            for old, new in q.swaps:
                text = text.replace(old, fill(new, values))
            return text.replace("**", "")
        for o, keep in zip(c.options, q.keep):
            change = q.changes.get(o.name)
            changed = change is not None and _over(change, values)
            effect = words(o.problem)
            if FITS[o.verdict] in ("ours", "fine"):  # a good option gets its reason first, then what it costs
                effect = (f"{c.why} " if FITS[o.verdict] == "ours" else "") + f"The trade-off: {effect[0].lower()}{effect[1:]}"
            options.append({"text": o.name, "keep": keep, "fit": change.fit if changed else FITS[o.verdict],
                            "effect": fill(change.effect, values) if changed else effect,
                            "rows": [[need, words(answer)] for need, answer in zip(c.must, o.answers)] + [["Choose it when", o.choose_when]]})
        options.sort(key=lambda o: o["text"])  # so our choice isn't always the first one
        questions.append({"id": q.id, "section": "Choices", "ask": q.question, "experienced": q.experienced, "options": options})
    first = {"approved": approved(built), "questions": questions, "record": s.record, "ready": 7 if s.parts else 5,
             "fields": [_item(i, values) for i in s.fields], "parts": [_item(i, values) for i in s.parts], "writes": [w.model_dump() for w in s.writes]}
    if not s.parts:
        return first
    sizes = {name: sizing(built, values, flag) for name, flag in (("plain", False), ("cache", True))}
    limits = {"lb": "limit_load_balancer", "app": "limit_service", "cache": "limit_cache"}
    return first | {
            "sizes": sizes,
            "limits": {part: f"One handles {show(values[name])} QPS" for part, name in limits.items()} | {
                "db": "The total for each shard: one primary, and the rest are standbys",
                "shards": f"Each holds up to {show(values['server_gb'])} GB and handles {show(values['limit_database'])} QPS. 1 means no sharding"},
            "hint": f"Your peak is about {rough(max(1, values['total_busy']))} QPS. Divide it by the capacity of one server, and round up. Then add a spare for redundancy. "
                    f"For the database, check storage too: about {rough(values['storage_gb'] * values['index_factor'])} GB with indexes. Use the larger result."}


@cache
def _has_design(problem_id: str) -> bool:
    return any(p.parent.name == problem_id for p in packs.CONTENT.glob("*/practice-design.json"))


@cache
def design_lesson(problem_id: str) -> DesignLesson:
    return DesignLesson(lesson=practice.lesson(problem_id),
                        steps=DesignSteps.model_validate_json((packs.CONTENT / problem_id / "practice-design.json").read_text()))


def fingerprint(built: DesignLesson) -> str:
    """Covers the pack's requirements and designs too, because these steps teach them."""
    pack = built.lesson.pack
    part = {"steps": built.steps.model_dump(mode="json", exclude_defaults=True), "earlier": practice.fingerprint(built.lesson)}
    if pack.designs:
        part["designs"] = packs.fingerprint(pack, "designs")
    return hashlib.sha256(json.dumps(part, sort_keys=True).encode()).hexdigest()


def approved(built: DesignLesson) -> bool:
    return packs._approvals(built.steps.id).get("practice-design", {}).get("fingerprint") == fingerprint(built)


def ready(problem_id: str) -> bool:
    return practice.ready(problem_id) and _has_design(problem_id) and (os.environ.get("GUIDE_PREVIEW") == "1" or approved(design_lesson(problem_id)))


def review(built: DesignLesson) -> str:
    """Everything a learner may be told, and what replaces it when their decisions differ from ours."""
    s, features = built.steps, built.lesson.steps.features
    ours = known(built, {}, None, [i for i, f in enumerate(features) if f.kind != "extra"])
    kinds = {"core": "Must have", "ours": "We include it", "extra": "Not needed yet", "poor": "Leave it out"}
    fits = {"ours": "Our choice", "fine": "Also fine", "possible": "Possible, but others fit better", "poor": "Poor fit here"}

    def when(c) -> str:
        words = c.amount
        for i, f in enumerate(features):
            words = words.replace(f"kept_{i}", f'they chose "{f.text}"')
        if words == c.amount:
            words = {"cache_needed": "a cache would save shards", "shards_needed": "they need more than one shard",
                     "creates_busy": "one database can't handle this write QPS"}.get(words, f"{c.amount} is more than {c.limit}")
        return words

    last = 7 if s.parts else 5
    lines = [f"# {built.lesson.pack.title}: steps 4 to {last}", "",
             f"**Status: {'approved' if approved(built) else 'waiting for the owner'}.** "
             "Made by `python -m app.practice_design review`. Change `practice-design.json`, not this file.", "",
             "Shown with our own numbers. Lines starting with **If** replace the one above them when the learner decided something different.", ""]
    for title, items in ((f"4. Data model: what must you keep for each {'link' if s.record == 'URL record' else s.record.split()[0]}?", s.fields), ("6. High-level design: which components does it need?", s.parts)):
        if not items:
            continue
        lines += [f"## {title}", "| Item | We say | Feedback |", "|---|---|---|"]
        for i in items:
            plain = i.model_copy(update={"change": None})
            lines.append(f"| {i.text} | {kinds[i.kind]} | {_item(plain, ours)['note']} |")
            if i.change:
                lines.append(f"| **If** {when(i.change)} | {kinds[i.change.kind]} | {fill(i.change.note, ours)} |")
        lines.append("")
    if s.parts:
        lines += ["## 6. High-level design: how many of each?", "With our numbers. Our simulator tests whatever the learner enters.", "",
                  "| Part | Working | Spares | Total |", "|---|---|---|---|",
                  *(f"| {r['name']} | {r['why']} | {r['spares']} | {r['copies']} |" for r in sizing(built, ours, False)), ""]
    lines += ["## Questions"]
    for q in s.questions:
        lines += [f"**{q.section}: {fill(q.ask, ours)}**" + (" (experienced only)" if q.experienced else ""), "", "| Option | We say | Feedback |", "|---|---|---|"]
        for o in q.options:
            lines.append(f"| {o.text} | {fits[o.fit]} | {_option(o.model_copy(update={'change': None}), ours)['effect']} |")
            if o.change:
                lines.append(f"| **If** {when(o.change)} | {fits[o.change.fit]} | {fill(o.change.effect, ours)} |")
        lines.append("")
    if not s.parts:
        return "\n".join(lines)
    lines += ["## 7. Choices", "The comparison itself is the one you approved in REVIEW-DESIGNS.md. Only these lines change with the learner's numbers:", ""]
    for q in s.decisions:
        lines.append(f"- **{q.question}**" + (" (experienced only)" if q.experienced else "") + ("" if q.changes or q.swaps else " Nothing changes."))
        lines += [f"  - {name}, **if** {when(c)}: {fits[c.fit]}. {c.effect}" for name, c in q.changes.items()]
        lines += [f"  - \"{old}\" uses their number" for old, _ in q.swaps]
    lines += ["", "With our numbers, a learner who picks one of these is told:", ""]
    for q in view(built, ours)["questions"]:
        if q["section"] == "Choices":
            lines += [f"**{q['ask']}**", "", *(f"- {o['text']}: {fits[o['fit']]}. {o['effect']}" for o in q["options"]), ""]
    lines += ["## Written answers (experienced only)"]
    for w in s.writes:
        lines += [f"**{w.ask}**", "", *(f"- {g}" for g in w.good_answer), ""]
    return "\n".join(lines)


def main(args: list[str]) -> None:
    if len(args) != 2 or args[0] not in ("review", "approve"):
        raise SystemExit(__doc__)
    built, folder = design_lesson(args[1]), packs.CONTENT / args[1]
    if args[0] == "approve":
        saved = packs._approvals(args[1]) | {"practice-design": {"fingerprint": fingerprint(built), "date": date.today().isoformat()}}
        (folder / "approval.json").write_text(json.dumps(saved, indent=2) + "\n")
    last = 7 if built.steps.parts else 5
    (folder / f"REVIEW-STEPS-4-{last}.md").write_text(review(built))
    print(f"{'Approved' if args[0] == 'approve' else 'Wrote'} steps 4 to {last} of {args[1]}.")


if __name__ == "__main__":
    main(sys.argv[1:])
