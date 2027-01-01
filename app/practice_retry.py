"""After step 10, one requirement changes. The learner predicts which components need more capacity, updates their
counts, and compares both with what our code works out from their own design. No model is involved.

Approved separately from the steps:
    python -m app.practice_retry review url-shortener
    python -m app.practice_retry approve url-shortener     (only the owner runs this)
"""
import hashlib
import json
import os
import sys
from datetime import date
from functools import cache
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from . import packs, practice_design, practice_run
from .packs import ROUGH, Strict, fill, rough, show, work_out
from .practice_design import NAMES, Check, Counts, DesignLesson, shard_load, sizing

Part = Literal["lb", "app", "cache", "db"]
Need = Literal["more", "same", "close"]  # "close": near the limit, so either prediction is right
LIMITS = {"lb": "limit_load_balancer", "app": "limit_service", "cache": "limit_cache", "db": "limit_database"}
PLURAL = {"lb": "load balancers", "app": "app servers", "cache": "cache servers", "db": "shards"}


class Instead(Strict):
    """Replaces the text when `amount` is above 0. The first that applies wins."""
    amount: str
    effect: str


class Reason(Strict):
    why: str
    instead: list[Instead]
    act: str  # what to do, shown only when this component may need more
    act_instead: list[Instead]
    step: int = Field(ge=1, le=10)  # the step that teaches it


class Change(Strict):
    id: str
    name: str
    said: str  # what the interviewer says
    stays: str
    grows: dict[str, float]
    parts: dict[Part, Reason]


class RetrySteps(Strict):
    id: str
    changes: list[Change] = Field(min_length=2)


class RetryLesson(BaseModel):
    design: DesignLesson
    steps: RetrySteps

    @model_validator(mode="after")
    def they_agree(self):
        values = ours(self)
        for change in self.steps.changes:
            if set(change.parts) != set(NAMES):
                raise ValueError(f"{change.id}: explain every component.")
            if not set(change.grows) <= set(values):
                raise ValueError(f"{change.id}: only a number we work out can grow.")
            for text in (t for r in change.parts.values() for t in (r.why, r.act, *(x.effect for x in (*r.instead, *r.act_instead)))):
                fill(text, _flags(values, values, our_counts(self, values, False)))
            for with_cache in (False, True):
                needs = {r["id"]: r["need"] for r in compare(self, change.id, values, our_counts(self, values, with_cache), {})}
                if not {"more", "same"} <= set(needs.values()):
                    raise ValueError(f"{change.id}: with our design, something must grow and something must stay the same.")
        return self


class Prediction(BaseModel):
    """One component: what they predicted, what it needs, and why."""
    id: Part
    name: str
    guess: Literal["more", "same"] | None
    need: Need
    right: bool
    load: str
    why: str
    step: int
    review: bool  # offer the step: they predicted wrong, or an earlier decision is the real problem


def ours(built: RetryLesson) -> dict[str, float]:
    kept = [i for i, f in enumerate(built.design.lesson.steps.features) if f.kind != "extra"]
    return known(built, {}, None, kept, {})


def known(built: RetryLesson, assumptions: dict[str, float], target: float | None, kept: list[int], choices: dict[str, int]) -> dict[str, float]:
    reads, chosen = next(q for q in built.design.steps.questions if q.id == "reads").options, choices.get("reads", -1)
    replicas = float(0 <= chosen < len(reads) and reads[chosen].fit != "ours")
    return practice_design.known(built.design, assumptions, target, kept) | practice_design.shard_key(built.design, choices) | {"reads_replica": replicas}


def our_counts(built: RetryLesson, values: dict[str, float], with_cache: bool) -> Counts:
    rows = sizing(built.design, values, with_cache)
    return Counts(**{"cache": 0} | {r["part"]: r["copies"] for r in rows}, shards=rows[-1]["shards"])


def find(built: RetryLesson, change_id: str) -> Change:
    for change in built.steps.changes:
        if change.id == change_id:
            return change
    raise ValueError("Choose one of the changes.")


def grown(change: Change, values: dict[str, float]) -> dict[str, float]:
    return practice_design._derive(values | {name: values[name] * times for name, times in change.grows.items()})


def cache_full(values: dict[str, float], counts: Counts) -> bool:
    """The same rules as simulate.py: every request goes to the cache, and an overloaded cache absorbs nothing."""
    return bool(counts.cache) and values["total_busy"] > counts.cache * values["limit_cache"]


def _loads(values: dict[str, float], counts: Counts) -> dict[str, tuple[float, float]]:
    """What arrives at each component they have, and what it can handle. For the database, the busiest shard."""
    found = {part: (values["total_busy"], getattr(counts, part) * values[LIMITS[part]]) for part in ("lb", "app", "cache") if getattr(counts, part)}
    absorbs = bool(counts.cache) and not cache_full(values, counts)
    return found | {"db": (shard_load(values, counts.shards, absorbs), values["limit_database"])}


def _space(values: dict[str, float], counts: Counts) -> tuple[float, float]:
    return values["storage_gb"] * values["index_factor"], values["server_gb"] * counts.shards


def shares(values: dict[str, float], counts: Counts) -> dict[str, float]:
    """How full each component is at peak. 1 is full. The database is full when its traffic or its storage is."""
    found = {part: load / room for part, (load, room) in _loads(values, counts).items()}
    space, room = _space(values, counts)
    return found | {"db": max(found["db"], space / room)}


def with_replicas(values: dict[str, float], counts: Counts) -> float | None:
    """How full the busiest database server is when replicas answer the reads. None if they don't."""
    if not values.get("reads_replica") or counts.db < 2:
        return None
    writes = values["creates_busy"] / (1 if values.get("time_key") else counts.shards)
    reads = _loads(values, counts)["db"][0] - writes
    space, room = _space(values, counts)
    return max((writes + reads / (counts.db - 1)) / values["limit_database"], space / room)


def need(built: RetryLesson, part: str, before: dict[str, float], later: dict[str, float], counts: Counts) -> tuple[Need, str]:
    """Whether the change means more of this component, and a sentence if that isn't clear-cut."""
    was, share, copies = shares(before, counts)[part], shares(later, counts)[part], getattr(counts, part)
    if part == "db" and share > ROUGH:
        shared = with_replicas(later, counts)
        if shared is not None and shared <= ROUGH:
            return "close", "That counts every read on the primary. You read from replicas, and they can share this load, so either answer is fine."
    if share > ROUGH:
        if was > ROUGH and share <= was * 1.1:
            return "close", "It was already too small before the change, and the change hardly affects it. So either answer is fine, but fix it."
        return "more", "It was already too small before the change." if was > ROUGH else ""
    if share > 1:
        what = ("Its storage" if _space(later, counts)[0] / _space(later, counts)[1] >= share else "Its QPS") if part == "db" else "Its load"
        return "close", f"{what} is right at the limit, so either answer is fine."
    if part != "db" and copies > 1 and share * copies / (copies - 1) > 1:
        return "close", "It has room, but if one fails at peak, the others can't carry all the traffic. So either answer is fine."
    size = lambda v: next(((r["copies"], r["shards"]) for r in sizing(built.design, v, bool(counts.cache)) if r["part"] == part))
    (old, old_shards), (new, new_shards) = size(before), size(later)
    if (new > old and new > copies) or (part == "db" and new_shards > old_shards and new_shards > counts.shards):
        return "close", "It has room, but we would add a little more as a spare. So either answer is fine."
    return "same", ""


def _flags(before: dict[str, float], later: dict[str, float], counts: Counts) -> dict[str, float]:
    space, room = _space(later, counts)
    return later | {"cache_used": float(counts.cache > 0), "cache_full": float(cache_full(later, counts)), "hit_percent": round(later["hit_share"] * 100),
                    "only_space": float(space > room and _loads(later, counts)["db"][0] <= later["limit_database"]),
                    "added_percent": max(1, round((later["total_busy"] / before["total_busy"] - 1) * 100))}


def _servers(part: str, copies: int) -> str:
    return f"{show(copies)} {PLURAL[part] if copies != 1 else PLURAL[part][:-1]}"


def _say_load(part: str, values: dict[str, float], counts: Counts) -> str:
    load, room = _loads(values, counts)[part]
    if part != "db":
        copies = getattr(counts, part)
        return f"At peak, about {rough(max(1, load))} QPS arrives. Your {_servers(part, copies)} can handle about {rough(room)}."
    space, has = _space(values, counts)
    return (f"{'The database' if counts.shards == 1 else 'The busiest shard'} gets about {rough(max(1, load))} QPS at peak and can handle about {rough(room)}. "
            f"The data needs {'less than 1' if space < 1 else f'about {rough(space)}'} GB, and you have room for about {rough(has)} GB.")


def _pick(text: str, instead: list[Instead], flags: dict[str, float]) -> str:
    return fill(next((x.effect for x in instead if work_out(x.amount, flags) > 0), text), flags)


def compare(built: RetryLesson, change_id: str, values: dict[str, float], counts: Counts, guesses: dict[str, str]) -> list[dict]:
    """Their predictions beside what their own design needs after the change."""
    change = find(built, change_id)
    later, rows = grown(change, values), []
    flags = _flags(values, later, counts)
    for part in _loads(later, counts):
        reason, guess = change.parts[part], guesses.get(part)
        found, note = need(built, part, values, later, counts)
        acts = found == "more" or (found == "close" and shares(later, counts)[part] > ROUGH and "replicas" not in note)
        why = [_pick(reason.why, reason.instead, flags), _pick(reason.act, reason.act_instead, flags) if acts else ""]
        key = acts and part == "db" and (flags["time_key"] or flags["other_key"] and "opens_busy" in change.grows)
        rows.append(Prediction(id=part, name=NAMES[part].capitalize(), guess=guess, need=found, right=found == "close" or guess == found, load=" ".join(x for x in (_say_load(part, later, counts), note) if x),
                               why=" ".join(x for x in why if x), step=4 if key else reason.step, review=bool(key) or not (found == "close" or guess == found)).model_dump())
    return rows


def bottleneck(values: dict[str, float], counts: Counts) -> list[str]:
    """Our answer to "which component is the bottleneck, and why?", from their own design."""
    found, shared = shares(values, counts), with_replicas(values, counts)
    if shared is not None:
        found["db"] = shared
    full = sorted(found.items(), key=lambda x: -x[1])
    (first, share), (second, next_share) = full[:2]
    the = lambda part: f"the {NAMES[part]}" if part in ("db", "cache") or getattr(counts, part) == 1 else f"the {NAMES[part]}s"
    lines = [f"The bottleneck is {the(first)}." if next_share * ROUGH < share else f"The bottleneck is {the(first)} or {the(second)}. They are about equally full, so either answer is fine."]
    if share <= ROUGH:
        lines = [f"Nothing is clearly overloaded. The fullest component is {the(first)}."]
    lines.append(f"{NAMES[first].capitalize()}: {_say_load(first, values, counts)}")
    if shared is not None:
        lines.append("You read from replicas, so we split the reads between them here.")
    if share > ROUGH and next_share * ROUGH >= share:
        lines.append(f"{NAMES[second].capitalize()}: {_say_load(second, values, counts)}")
    if "db" in (first, second)[:1 if next_share * ROUGH < share else 2] and share > ROUGH:
        load, limit = _loads(values, counts)["db"]
        space, room = _space(values, counts)
        over = [name for name, full in (("QPS", load / limit if shared is None else shared if shared > space / room else 0), ("storage", space / room)) if full > 1]
        if over:
            lines.append(f"For the database, the reason is {' and '.join(over)}." + (" Its QPS is within the limit." if over == ["storage"] else " Its storage still has room." if over == ["QPS"] else ""))
    return lines


def view(built: RetryLesson, values: dict[str, float], counts: Counts) -> dict:
    """What the learner needs before they predict. It doesn't say what changes."""
    figures = lambda v: {"Peak read QPS": v["opens_busy"], "Peak write QPS": v["creates_busy"], "Storage with indexes (GB)": v["storage_gb"] * v["index_factor"]}
    amount = lambda x: rough(x) if x >= 1 else "less than 1"
    changes = []
    for change in built.steps.changes:
        later = grown(change, values)
        now, then = figures(values), figures(later)
        changes.append({"id": change.id, "name": change.name, "said": change.said, "stays": change.stays, "bottleneck": bottleneck(later, counts),
                        "figures": [{"name": n, "now": amount(now[n]), "then": amount(then[n]), "changed": now[n] != then[n]} for n in now]})
    each = {"lb": "One handles {} QPS", "app": "One handles {} QPS", "cache": f"One handles {{}} QPS. It absorbs about {round(values['hit_share'] * 100)}% of the reads", "db": f"Each shard handles {{}} QPS and stores {show(values['server_gb'])} GB"}
    have = {part: _servers(part, getattr(counts, "shards" if part == "db" else part)) for part in _loads(values, counts)}
    return {"changes": changes, "parts": [{"id": part, "name": NAMES[part].capitalize(), "have": text, "limit": each[part].format(show(values[LIMITS[part]])) + "."} for part, text in have.items()],
            "limits": {part: each[part].format(show(values[LIMITS[part]])) + "." for part in NAMES}}


def test(built: RetryLesson, change_id: str, values: dict[str, float], counts: Counts, later_counts: Counts, guesses: dict[str, str]) -> dict:
    """Runs their updated design with the changed traffic, and says where they added something that doesn't help."""
    later = grown(find(built, change_id), values)
    tested = practice_design.test(built.design, later, later_counts)
    checks, shared = list(tested.checks), with_replicas(later, later_counts)
    if shared is not None and shared <= ROUGH:  # the simulator counts every read on the primary
        checks = [Check(kind="watch", say="On the primary alone, the reads would overload the database. You read from replicas, and they can share this load. The trade-off is replication lag.")
                  if c.kind == "breaks" and c.say.startswith(("The database is a bottleneck", "Every shard is a bottleneck")) else c for c in checks]
    passed = all(c.kind != "breaks" for c in checks)
    endless = _loads(later, later_counts.model_copy(update={"shards": 10_000_000}))["db"][0]  # what more shards can never take away
    sized = sizing(built.design, later, bool(later_counts.cache) or bool(later["cache_needed"]))
    enough = {r["part"]: r["shards"] if r["part"] == "db" else r["copies"] for r in sized}
    for part in _loads(values, counts):
        size = "shards" if part == "db" else part
        if getattr(later_counts, size) > max(getattr(counts, size), enough.get(part, 0)) and need(built, part, values, later, counts)[0] == "same":
            checks.append(Check(kind="watch", say=f"You added {PLURAL[part]}, but {'it' if getattr(counts, size) == 1 else 'they'} already had room for this change. Extra servers cost money, so say why you want them."))
    return {"passed": passed, "checks": [c.model_dump() for c in checks], "predictions": compare(built, change_id, values, counts, guesses), "sizes": sized,
            "key_problem": not passed and bool(later["other_key"]) and endless > later["limit_database"] * ROUGH and (shared is None or shared > ROUGH)}


def _has_retry(problem_id: str) -> bool:
    return any(p.parent.name == problem_id for p in packs.CONTENT.glob("*/practice-retry.json"))


@cache
def retry_lesson(problem_id: str) -> RetryLesson:
    return RetryLesson(design=practice_design.design_lesson(problem_id),
                       steps=RetrySteps.model_validate_json((packs.CONTENT / problem_id / "practice-retry.json").read_text()))


def fingerprint(built: RetryLesson) -> str:
    part = {"steps": built.steps.model_dump(mode="json"), "earlier": practice_design.fingerprint(built.design)}
    return hashlib.sha256(json.dumps(part, sort_keys=True).encode()).hexdigest()


def approved(built: RetryLesson) -> bool:
    return packs._approvals(built.steps.id).get("practice-retry", {}).get("fingerprint") == fingerprint(built)


def ready(problem_id: str) -> bool:
    return _has_retry(problem_id) and practice_run.ready(problem_id) and (os.environ.get("GUIDE_PREVIEW") == "1" or approved(retry_lesson(problem_id)))


WHEN = {"cache_used * other_key": "they use a cache, and their shard key isn't the short code", "other_key": "their shard key isn't the short code, and they have no cache", "cache_used": "they use a cache",
        "cache_full": "their cache is overloaded", "only_space": "only their storage is too small", "time_key": "they shard by date"}


def review(built: RetryLesson) -> str:
    values, says = ours(built), {"more": "Needs more", "same": "Stays the same", "close": "Either answer"}
    lines = [f"# {built.design.lesson.pack.title}: the changed retry problem", "",
             f"**Status: {'approved' if approved(built) else 'waiting for the owner'}.** Made by `python -m app.practice_retry review`. Change `practice-retry.json`, not this file.", "",
             "Shown with our own numbers. The app uses the learner's numbers and design. Lines starting with **If** apply when they decided something different.", ""]
    for change in built.steps.changes:
        later = grown(change, values)
        lines += [f"## {change.name}", "", f"Interviewer: {change.said}", "", change.stays, ""]
        for with_cache in (False, True):
            counts, after = our_counts(built, values, with_cache), our_counts(built, later, with_cache or bool(later["cache_needed"]))
            lines += [f"**{'With' if with_cache else 'Without'} a cache**", "", "| Component | Before | Our new size | Right answer | We say |", "|---|---|---|---|---|"]
            for r in compare(built, change.id, values, counts, {}):
                size = "shards" if r["id"] == "db" else r["id"]
                lines.append(f"| {r['name']} | {_servers(r['id'], getattr(counts, size))} | {_servers(r['id'], getattr(after, size))} | {says[r['need']]} | {r['why']} {r['load']} |")
            lines += ["", f"Our new design has {after.cache} cache servers." if after.cache and not with_cache else "", f"**Which component is the bottleneck, and why?** (experienced only) {' '.join(bottleneck(later, counts))}", ""]
        for part, reason in change.parts.items():
            lines += [f"- {NAMES[part].capitalize()}, **if** {WHEN[x.amount]}: {fill(x.effect, _flags(values, later, our_counts(built, values, False)))}" for x in reason.instead]
            lines += [f"- {NAMES[part].capitalize()}, when it needs more and **if** {WHEN[x.amount]}: {fill(x.effect, _flags(values, later, our_counts(built, values, False)))}" for x in reason.act_instead]
        lines.append("")
    return "\n".join(lines) + "\n"


def main(args: list[str]) -> None:
    if len(args) != 2 or args[0] not in ("review", "approve"):
        raise SystemExit(__doc__)
    built, folder = retry_lesson(args[1]), packs.CONTENT / args[1]
    if args[0] == "approve":
        saved = packs._approvals(args[1]) | {"practice-retry": {"fingerprint": fingerprint(built), "date": date.today().isoformat()}}
        (folder / "approval.json").write_text(json.dumps(saved, indent=2) + "\n")
    (folder / "REVIEW-RETRY.md").write_text(review(built))
    print(f"{'Approved' if args[0] == 'approve' else 'Wrote'} the changed retry problem of {args[1]}.")


if __name__ == "__main__":
    main(sys.argv[1:])
