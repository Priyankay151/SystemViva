"""Steps 8 to 10: failures and growth, running it, security, and a recap of the design the learner built.

Approved separately from the earlier steps:
    python -m app.practice_run review url-shortener
    python -m app.practice_run approve url-shortener     (only the owner runs this)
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

from . import packs, practice_design
from .packs import ROUGH, Strict, fill, show, work_out
from .practice import Write
from .practice_design import NAMES, Counts, DesignLesson, Fit, Kind, sizing

Section = Literal["Failures and growth", "Running it", "Security and constraints"]


class Instead(Strict):
    """Replaces the feedback, and the verdict if given, when `amount` is above 0. The first that applies wins."""
    amount: str
    fit: Fit | None
    effect: str


class Also(Strict):
    amount: str
    say: str


class Option(Strict):
    text: str
    keep: str | None  # how the decision reads beside the task; nothing for questions of fact
    effect: str
    fit: Fit
    instead: list[Instead]
    also: list[Also]


class Question(Strict):
    id: str
    section: Section
    ask: str
    fact: bool  # it has a right answer, so we don't call it "our choice"
    experienced: bool
    only_if: str | None
    options: list[Option] = Field(min_length=3, max_length=3)


class Item(Strict):
    text: str
    kind: Kind
    note: str


class WriteStep(Write):
    id: str
    section: Section


class RunSteps(Strict):
    id: str
    questions: list[Question]
    watch: list[Item]
    protect: list[Item]
    writes: list[WriteStep]


class RunLesson(BaseModel):
    design: DesignLesson
    steps: RunSteps

    @model_validator(mode="after")
    def they_agree(self):
        values, wrong = ours(self), []
        for q in self.steps.questions:
            if [_option(o, values)["fit"] for o in q.options].count("ours") != 1:
                wrong.append(f"{q.id}: exactly one option must be ours.")
            if q.fact == any(o.keep for o in q.options):
                wrong.append(f"{q.id}: only a decision is kept beside the task.")
            for o in q.options:
                for text in (*(x.effect for x in o.instead), *(x.say for x in o.also)):
                    fill(text, values)
        if "growth_fix" not in {q.id for q in self.steps.questions}:
            wrong.append("Growth needs a question about what to add first.")
        if wrong:
            raise ValueError(" ".join(wrong))
        view(self, values)
        return self


def limits(values: dict[str, float], counts: Counts) -> dict[str, float]:
    """How many times the busiest traffic each part can take before it is full."""
    work = values["missed_busy"] if counts.cache else values["total_busy"]
    found = {"lb": counts.lb * values["limit_load_balancer"] / values["total_busy"], "app": counts.app * values["limit_service"] / values["total_busy"]}
    if counts.cache:
        found["cache"] = counts.cache * values["limit_cache"] / values["opens_busy"]
    return found | {"db": counts.shards * values["limit_database"] / work}


def known(built: RunLesson, values: dict[str, float], counts: Counts | None, choices: dict[str, int]) -> dict:
    """Adds what follows from the design they drew. Without one, we use the design sized for their numbers."""
    if counts is None:
        rows = sizing(built.design, values, bool(values["cache_needed"]))
        counts = Counts(**{"cache": 0} | {r["part"]: r["copies"] for r in rows}, shards=rows[-1]["shards"])
    saved = next(q for q in built.design.steps.questions if q.id == "saved")
    chosen = choices.get("saved", -1)
    reads = next(q for q in built.design.steps.questions if q.id == "reads").options
    read = choices.get("reads", -1)
    room = {part: 1.0 if 1 / ROUGH <= times < 1 else times for part, times in limits(values, counts).items()}  # just over is still a guess
    space = values["storage_gb"] * values["index_factor"]
    down = 1 - values["target"]
    return values | {
        "servers": float(counts.lb + counts.app + counts.cache + counts.db * counts.shards),
        "counts": counts, "limits": room, "room": _times(min(room.values())),
        "cache_used": float(counts.cache > 0), "shards": float(counts.shards), "more_standbys": float(counts.db > 2),
        "good_saved": float(not 0 <= chosen < len(saved.options) or saved.options[chosen].fit == "ours"),
        "no_standby": float(counts.db == 1), "standby": float(counts.db > 1),
        "reads_replica": float(counts.db > 1 and 0 <= read < len(reads) and reads[read].fit != "ours"),
        "changes": float(any(values.get(f"kept_{i}") for i in (2, 5))),  # disabling or editing a URL
        "reads_any": float(counts.db > 1 and 0 <= read < len(reads) and reads[read].fit == "poor"),
        "reads_most": float(values["opens_busy"] > values["creates_busy"]), "strict": float(values["target"] > 0.9995),
        "down": 30 * 24 * 60 * down, "one_in": round(1 / down),
        "app_spares": max(0, counts.app - math.ceil(values["total_busy"] / values["limit_service"])),
        "restore_hours": max(0.1, space / counts.shards / values["restore_speed"] / 3600),  # shards are restored side by side
        "years_full": values["server_gb"] * counts.shards / (space / values["years_kept"])}


def ours(built: RunLesson) -> dict:
    kept = [i for i, f in enumerate(built.design.lesson.steps.features) if f.kind != "extra"]
    return known(built, practice_design.known(built.design, {}, None, kept), None, {})


def _times(room: float) -> float:
    """Rounded down, so we never promise more room than there is."""
    steps = 100 if room < 1.1 else 10 if room < 10 else 1
    return math.floor(room * steps) / steps


def _say(text: str, values: dict) -> str:
    room = values["room"]
    act = ("Your design is already overloaded at peak, so add capacity now." if room < 1 / ROUGH else
           "Your design is at its limit at peak, so add capacity before traffic grows." if room < 1.1 else
           f"Add capacity before you reach {packs.about(room)} times your peak QPS, because your bottleneck is full at that point.")
    return fill(text.replace("{act}", act), values)


def _full(times: float) -> str:
    """For example "overloaded above about 1.4 times your peak QPS"."""
    if times < 1:
        return "already overloaded at your peak traffic, so add capacity here first"
    return "at its limit at your peak QPS, so it has no room to grow" if times < 1.1 else f"overloaded above about {packs.about(_times(times))} times your peak QPS"


def _applies(formula: str, values: dict) -> bool:
    return work_out(formula, values) > 0


def _option(option: Option, values: dict) -> dict:
    found = next((x for x in option.instead if _applies(x.amount, values)), None)
    effect = " ".join([found.effect if found else option.effect, *(x.say for x in option.also if _applies(x.amount, values))])
    return {"text": option.text, "keep": option.keep, "fit": (found and found.fit) or option.fit, "effect": _say(effect, values), "rows": []}


def _first_limit(values: dict) -> dict:
    """Which of their own parts is full first. Worked out, so it is right for any design."""
    room = values["limits"]
    least = min(room.values())
    options = []
    for part, times in room.items():
        first, close = times <= least * 1.05, times <= least * 1.3  # with guesses, a close second isn't a mistake
        say = f"{_full(times)[0].upper()}{_full(times)[1:]}." + ("" if first or not close else " It comes just after the first bottleneck, and with rough numbers either could be first.")
        options.append({"text": f"The {NAMES[part]}{'s' if part in ('lb', 'app') else ''}", "keep": None, "fit": "ours" if first else "fine" if close else "poor", "effect": say, "rows": []})
    return {"id": "first_limit", "section": "Failures and growth", "ask": "Traffic keeps growing. Which component in your design becomes the bottleneck first?",
            "fact": True, "experienced": False, "options": options}


def _changed(values: dict) -> str:
    """Which URLs can change after they are saved, from the features they kept."""
    words = " or ".join(word for i, word in ((5, "edited"), (2, "disabled")) if values.get(f"kept_{i}"))
    return f"{'an' if words.startswith('e') else 'a'} {words}"


def _replica_cost(values: dict) -> str:
    late = f"{_changed(values)} URL may be out of date for a moment"
    if values["reads_any"]:
        return "You read from any replica, so a new URL may not be found for a moment" + (f", and {late}." if values["changes"] else ".")
    return f"You read from a replica first, so {late}." if values["changes"] else "You read from a replica first, so a URL that hasn't reached it yet needs a second lookup."


def recap(values: dict) -> list[list[str]]:
    c, room = values["counts"], values["limits"]
    first = min(room, key=room.get)

    def many(n: int, name: str) -> str:
        return f"{show(n)} {name}{'' if n == 1 else 's'}"
    built = [many(c.lb, "load balancer"), many(c.app, "app server"), *([many(c.cache, "cache server")] if c.cache else []),
             many(c.db * c.shards, "database server") + (f" ({many(c.shards, 'shard')}, {many(c.db, 'server')} in each)" if c.shards > 1 else "")]
    pause = values["good_saved"] and c.db == 2
    full = values["years_full"]
    rows = [["What you built", f"{', '.join(built)}. That is {show(c.lb + c.app + c.cache + c.db * c.shards)} servers in all."],
            ["The trade-offs", ((_replica_cost(values) + " Our sizing still assumes that the primary serves all reads.") if values["reads_replica"] and c.db > 1
              else "There is no standby database, so a failure can lose data." if c.db == 1 else "The standby databases serve no traffic." if c.db * c.shards > 2 else "The standby database serves no traffic.")
             + (" Creates pause if a standby fails, because replication is synchronous." if pause else "")
             + (f" {_changed(values).capitalize()} URL may stay in the cache until its TTL expires, unless you also delete it there." if c.cache and values["changes"] else "")],
            ["The bottleneck", f"The {NAMES[first]}{'s' if first in ('lb', 'app') else ''}, {_full(room[first])}."],
            ["When storage runs out", f"After about {full:.1f} years, if new URLs keep coming at the same rate." if full < 100 else "Not for more than 100 years."]]
    if first != "db":
        grow = f"Add more {NAMES[first]}s first. That is easy, because they are stateless." if first != "cache" else "Add more cache servers first."
    elif not c.cache and values["reads_most"]:
        grow = "Add a cache now to take reads away, then shard the database when storage or write QPS grows." if room["db"] < 1 else "Add a cache when read QPS grows, then shard the database when storage or write QPS grows."
    else:
        grow = "Add more shards." if c.shards > 1 else "Shard the database."
    return [*rows, ["What to do next as it grows", grow]]


def _rate(amount: float) -> str:
    return packs.about(amount) if amount < 10 else packs.rough(amount)


def diagram(values: dict) -> dict:
    """The whole design, ready to draw. The page shows less of it to beginners."""
    c, handles = values["counts"], {k: f"One handles {show(values[f'limit_{k}'])} QPS" for k in ("load_balancer", "service", "cache", "database")}
    missed = values["missed_busy"] if c.cache else values["total_busy"]
    waits = values["good_saved"]

    def part(i: str, kind: str, name: str, copies: int, load: float, limit: str, does: str, **more) -> dict:
        return {"id": i, "kind": kind, "name": name, "copies": copies, "shards": 1, "load": f"{_rate(load)} QPS", "handles": limit, "does": does, **more}
    parts = [part("users", "traffic", "Users", 1, values["total_busy"], "", "They create and open short URLs."),
             part("lb", "traffic", "Load balancer", c.lb, values["total_busy"], handles["load_balancer"], "Spreads requests across the app servers, and stops sending traffic to one that fails."),
             part("app", "compute", "App server", c.app, values["total_busy"], handles["service"],
                  "Generates codes, validates URLs and serves redirects. It is stateless, so any server can handle any request.")]
    edges = [["users", "lb", _rate(values["total_busy"])], ["lb", "app", _rate(values["total_busy"])]]
    if c.cache:
        parts.append(part("cache", "fast", "Cache", c.cache, values["opens_busy"], handles["cache"],
                          "Keeps popular URLs in memory, so most reads never reach the database."))
        edges.append(["app", "cache", _rate(values["opens_busy"])])
    keeps = "Stores every URL durably, and rejects a code that is already used."
    if c.db > 1:
        keeps += (" Replication is synchronous: a create is confirmed only when a standby has it too." if waits else " A create is confirmed before the standby has it, so a failover can lose the newest URLs.") + " If the primary fails, we fail over to a standby."
    if c.shards > 1:
        keeps += " The shard key is the short code, so each read goes to one shard."
    parts.append(part("db", "data", "Database", c.db, missed / c.shards, handles["database"], keeps) | {"shards": c.shards})
    edges.append(["app", "db", _rate(missed)])
    return {"parts": parts, "edges": edges, "helpers": [
        {"name": "Monitoring", "under": "app", "does": "Tracks p95 latency, QPS, error rate and server health, and pages an engineer when the redirect error rate is too high."},
        {"name": "Backups", "under": "db", "does": "Taken every day" + (", because replication copies mistakes too." if c.db > 1 else ". With no standby, a backup is the only other copy of the data.") + " Test a restore regularly."}]}


def view(built: RunLesson, values: dict) -> dict:
    questions = []
    for q in built.steps.questions:
        if q.id == "growth_fix":
            questions.append(_first_limit(values))
        if q.only_if is None or _applies(q.only_if, values):
            questions.append({"id": q.id, "section": q.section, "ask": q.ask, "fact": q.fact, "experienced": q.experienced,
                              "options": [_option(o, values) for o in q.options]})
    items = {name: [{"text": i.text, "kind": i.kind, "note": _say(i.note, values)} for i in getattr(built.steps, name)] for name in ("watch", "protect")}
    return {"approved": approved(built), "questions": questions, **items, "writes": [w.model_dump() for w in built.steps.writes], "recap": recap(values), "diagram": diagram(values)}


@cache
def _has_run(problem_id: str) -> bool:
    return any(p.parent.name == problem_id for p in packs.CONTENT.glob("*/practice-run.json"))


@cache
def run_lesson(problem_id: str) -> RunLesson:
    return RunLesson(design=practice_design.design_lesson(problem_id),
                     steps=RunSteps.model_validate_json((packs.CONTENT / problem_id / "practice-run.json").read_text()))


def fingerprint(built: RunLesson) -> str:
    part = {"steps": built.steps.model_dump(mode="json"), "earlier": practice_design.fingerprint(built.design)}
    return hashlib.sha256(json.dumps(part, sort_keys=True).encode()).hexdigest()


def approved(built: RunLesson) -> bool:
    return packs._approvals(built.steps.id).get("practice-run", {}).get("fingerprint") == fingerprint(built)


def ready(problem_id: str) -> bool:
    return practice_design.ready(problem_id) and _has_run(problem_id) and (os.environ.get("GUIDE_PREVIEW") == "1" or approved(run_lesson(problem_id)))


WHEN = {"cache_used": "they use a cache", "shards - 1": "they use shards", "more_standbys": "they have two or more standbys",
        "standby * (1 - good_saved)": "they confirm without waiting for the standby", "standby": "they have a standby", "no_standby": "they have no standby", "no_standby * (shards - 1)": "they use shards without a standby", "1 - app_spares": "they have no spare app server",
        "1 - good_saved": "they confirm without waiting for the standby", "kept_2": "they included disabling URLs",
        "1 - kept_2": "they left out disabling URLs", "1 - reads_most": "write QPS is at least as high as read QPS", "strict": "their target is 99.99%",
        "reads_replica": "they read from replicas", "changes": "records can change", "changes * (1 - cache_used)": "records can change, and they have no cache yet", "kept_2 * good_saved * (1 - more_standbys)": "they included disabling URLs, and creates wait"}


def review(built: RunLesson) -> str:
    values, s = ours(built), built.steps
    choice = {"ours": "Our choice", "fine": "Also fine", "possible": "Possible, but others fit better", "poor": "Poor fit here"}
    fact = {"ours": "Right", "fine": "Close", "poor": "Not this one"}
    lines = [f"# {built.design.lesson.pack.title}: steps 8 to 10", "",
             f"**Status: {'approved' if approved(built) else 'waiting for the owner'}.** "
             "Made by `python -m app.practice_run review`. Change `practice-run.json`, not this file.", "",
             "Shown with our own numbers and design. Lines starting with **If** apply when the learner decided something different.", ""]
    for number, section in enumerate(("Failures and growth", "Running it", "Security and constraints"), 8):
        lines += [f"## {number}. {section}", ""]
        for title, items in ((("Which metrics would you monitor?", s.watch),) if number == 9 else (("What else would you do? (experienced only)", s.protect),) if number == 10 else ()):
            lines += [f"**{title}**", "", "| Item | We say | Feedback |", "|---|---|---|",
                      *(f"| {i.text} | {'Yes' if i.kind != 'poor' else 'Leave it out'} | {_say(i.note, values)} |" for i in items), ""]
        for q in (q for q in s.questions if q.section == section):
            if q.id == "growth_fix":
                first = _first_limit(values)
                lines += [f"**{first['ask']}** (worked out from their own design)", "", "| Option | We say | Feedback |", "|---|---|---|",
                          *(f"| {o['text']} | {fact[o['fit']]} | {o['effect']} |" for o in first["options"]), ""]
            says = fact if q.fact else choice
            lines += [f"**{q.ask}**" + (" (experienced only)" if q.experienced else "") + (f" (only if {WHEN[q.only_if]})" if q.only_if else ""), "",
                      "| Option | We say | Feedback |", "|---|---|---|"]
            for o in q.options:
                lines.append(f"| {o.text} | {says[o.fit]} | {fill(o.effect, values)} |")
                lines += [f"| **If** {WHEN[x.amount]} | {says[x.fit or o.fit]} | {fill(x.effect, values | ({'down': 30 * 24 * 60 * 0.0001} if x.amount == 'strict' else {}))} |" for x in o.instead]
                lines += [f"| **If** {WHEN[x.amount]}, we add | | {fill(x.say, values)} |" for x in o.also]
            lines.append("")
        for w in (w for w in s.writes if w.section == section):
            lines += [f"**{w.ask}** (experienced only)", "", *(f"- {g}" for g in w.good_answer), ""]
    lines += ["## Recap", "Worked out from their own design. With ours:", "", *(f"- **{a}:** {b}" for a, b in recap(values)), "",
              "It also lists every choice they made that we call a poor fit, so they can go back and change it."]
    return "\n".join(lines) + "\n"


def main(args: list[str]) -> None:
    if len(args) != 2 or args[0] not in ("review", "approve"):
        raise SystemExit(__doc__)
    built, folder = run_lesson(args[1]), packs.CONTENT / args[1]
    if args[0] == "approve":
        saved = packs._approvals(args[1]) | {"practice-run": {"fingerprint": fingerprint(built), "date": date.today().isoformat()}}
        (folder / "approval.json").write_text(json.dumps(saved, indent=2) + "\n")
    (folder / "REVIEW-STEPS-8-10.md").write_text(review(built))
    print(f"{'Approved' if args[0] == 'approve' else 'Wrote'} steps 8 to 10 of {args[1]}.")


if __name__ == "__main__":
    main(sys.argv[1:])
