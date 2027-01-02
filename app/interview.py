"""What an interviewer must cover for one problem, most critical first. The owner approves the order; no AI decides it.

    python -m app.interview review url-shortener
    python -m app.interview approve url-shortener     (only the owner runs this)

followups.py asks about the points, and attacks.py uses the ranked attacks.
"""
import hashlib
import json
import re
import sys
from datetime import date
from functools import cache
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from . import packs, practice_run
from .attacks import Attack, unit
from .delivery import providers
from .graph import Graph
from .packs import Strict, fill, work_out
from .problems import ALL
from .simulate import CACHE_HIT, CAPACITY, JOB, READS

PRIORITIES = {"must": "Must cover", "should": "Should cover", "extra": "If time allows"}
ROUNDS = 6  # follow-up questions in one interview, so it stays near 30 to 40 minutes
TEMPLATE = packs.CONTENT / "template.json"


class Required(Strict):
    """One thing a good answer says. A point is covered when all of them are there, and vague when only some are."""
    text: str
    experienced: bool


class Point(Strict):
    id: str = Field(pattern=r"^[a-z-]+$")
    priority: Literal["must", "should", "extra"]
    name: str
    step: str  # the guided step to practise when this is missed
    beginner_step: str | None  # when `step` teaches it to experienced learners only
    first: str | None  # what to do before that step, if it doesn't always teach this
    experienced: bool  # only experienced learners are asked
    why: str
    ask: str
    needs: list[Required] = Field(min_length=1)
    also_right: list[str]
    not_enough: list[str] = Field(min_length=1)
    hint: str
    bigger_hint: str
    answer: str


class Opening(Strict):
    """What the interviewer asks before any follow-up, in interview order: never components before requirements."""
    id: Literal["clarify", "estimate", "design", "size"]
    name: str
    ask: str
    placeholder: str
    help_from: str | None  # a point that already has the right hints and answer
    hint: str | None
    bigger_hint: str | None
    answer: str | None

    @model_validator(mode="after")
    def has_help(self):
        if any((text is None) != bool(self.help_from) for text in (self.hint, self.bigger_hint, self.answer)):
            raise ValueError(f"{self.id}: write a hint, a bigger hint and an answer, or take all three from a point.")
        return self


class Flow(Strict):
    action: str  # the action's name in problems.py
    name: str
    why: str


class RankedAttack(Strict):
    kill: Literal["database", "load_balancer", "service", "cache", "queue", "worker", "cdn", "storage", "provider"] | None  # a provider is another company's service
    times: int | None = Field(ge=2, le=100)
    ask: str
    why: str

    @model_validator(mode="after")
    def does_something(self):
        if self.kill is None and self.times is None:
            raise ValueError("An attack must remove a component, add traffic, or both.")
        return self


class Interview(Strict):
    id: str
    numbers: dict[str, str]
    opening: list[Opening]
    points: list[Point]
    flows: list[Flow]
    attacks: list[RankedAttack] = Field(min_length=1)

    @model_validator(mode="after")
    def adds_up(self):
        wrong, order = [], list(PRIORITIES)
        ranks = [order.index(p.priority) for p in self.points]
        if ranks != sorted(ranks):
            wrong.append("List the points in order: must, should, extra.")
        if [o.id for o in self.opening] != ["clarify", "estimate", "design", "size"]:
            wrong.append("Open in this order: clarify, estimate, design, size.")
        if bad := {o.help_from for o in self.opening if o.help_from} - {p.id for p in self.points}:
            wrong.append(f"No point called {', '.join(sorted(bad))}.")
        else:
            prompts(self)
        if len({p.id for p in self.points}) != len(self.points):
            wrong.append("Two points have the same id.")
        if not 1 <= ranks.count(0) <= ROUNDS:
            wrong.append(f"There must be 1 to {ROUNDS} must-cover points, so that one interview can reach them all.")
        if missing := set(steps()) - {p.step for p in self.points}:
            wrong.append(f"No point for: {', '.join(sorted(missing))}.")
        if unknown := {s for p in self.points for s in (p.step, p.beginner_step) if s} - set(steps()):
            wrong.append(f"Not a step: {', '.join(sorted(unknown))}.")
        wrong += [f"{p.id}: beginners need something to cover." for p in self.points if not p.experienced and all(n.experienced for n in p.needs)]
        if sorted(f.action for f in self.flows) != sorted(a.name for a in ALL[self.id].actions):
            wrong.append("Rank each action in problems.py once.")
        if len({(a.kill, a.times) for a in self.attacks}) != len(self.attacks):
            wrong.append("The same attack is listed twice.")
        for p in self.points:
            words(p, values(self))
        for a in self.attacks:
            question(a, self.id, "Database")
        if wrong:
            raise ValueError(" ".join(wrong))
        return self


@cache
def steps() -> dict[str, int]:
    """Each guided step's name and number."""
    names = [s["name"] for stage in json.loads(TEMPLATE.read_text()) for s in stage["sections"]]
    return {name: number for number, name in enumerate(names, 1)}


def guided(problem_id: str) -> bool:
    return (packs.CONTENT / problem_id / "practice-run.json").exists()


def values(built: Interview) -> dict[str, float]:
    if guided(built.id):
        known = practice_run.ours(practice_run.run_lesson(built.id))
    else:  # no guided steps yet, so the approved requirements and the simulator's limits are all there is
        known = packs.numbers(packs.load_pack(built.id).requirements) | {f"limit_{k}": v for k, v in CAPACITY.items() if k != "client"} | {"job": JOB}
        known["hit_percent"] = round(CACHE_HIT * 100)
    for name, formula in built.numbers.items():
        if name in known:
            raise ValueError(f"{name} is defined twice.")
        known[name] = work_out(formula, known)
    return known


def prompts(built: "Interview") -> list[dict]:
    """The opening prompts, with their numbers and help filled in."""
    known, points = values(built), {p.id: p for p in built.points}
    return [words(o if not o.help_from else o.model_copy(update={k: getattr(points[o.help_from], k) for k in ("hint", "bigger_hint", "answer")}), known) for o in built.opening]


def clarifying(built: "Interview") -> list[dict]:
    """The questions a learner should ask first, with our answers. Approved with the requirements."""
    return [{"question": c.question, "answer": c.our_answer} for c in packs.load_pack(built.id).requirements.clarify]


def words(point: BaseModel, known: dict[str, float]) -> dict:
    """A point with its numbers filled in. {{code}} stays as {code}."""
    def text(value):
        if isinstance(value, str):
            return fill(value.replace("{{", "\0").replace("}}", "\1"), known).replace("\0", "{").replace("\1", "}")
        return [text(v) for v in value] if isinstance(value, list) else {k: text(v) for k, v in value.items()} if isinstance(value, dict) else value
    return text(point.model_dump())


def points_for(built: Interview, level: Literal["beginner", "experienced"]) -> list[Point]:
    """The points this level is asked about, most critical first, with only what that level needs to say."""
    if level == "experienced":
        return built.points
    return [p.model_copy(update={"needs": [n for n in p.needs if not n.experienced], "step": p.beginner_step or p.step}) for p in built.points if not p.experienced]


def question(attack: RankedAttack, problem_id: str, name: str = "") -> str:
    peak = sum(a.rps for a in ALL[problem_id].actions)
    return attack.ask.replace("{name}", name).replace("{today}", packs.rough(peak)).replace("{qps}", packs.rough(peak * (attack.times or 1)))


def attacks_for(built: Interview, graph: Graph) -> list[Attack]:
    """The approved attacks that fit this design, in order. Components that aren't on the list come last."""
    found, later, outside = [], [], providers(graph) if any(a.channels for a in ALL[built.id].actions) else set()
    kind = {n.id: "provider" if n.id in outside else n.type for n in graph.nodes}
    for a in built.attacks:
        if a.kill is None:
            found.append(Attack(id=f"traffic:{a.times}", traffic=a.times, question=question(a, built.id)))
            continue
        for place, n in enumerate(sorted((n for n in graph.nodes if kind[n.id] == a.kill), key=lambda n: a.kill == "provider" and "push" not in f"{n.label} {n.id}".lower())):
            text = question(a, built.id, n.label)
            if n.type == "database" and any(READS.fullmatch(w) for w in re.findall(r"[a-z]+", f"{n.label} {n.id}".lower().replace("_", " "))):
                text = plain(n.label)  # a separate read database takes no writes
            # One failed provider teaches the lesson, so the others wait until the end.
            (later if place and a.kill == "provider" else found).append(Attack(id=f"traffic:{a.times}+kill:{n.id}" if a.times else f"kill:{n.id}", traffic=a.times or 1, killed=[n.id], question=text))
    listed = {a.kill for a in built.attacks} | {"client"}
    return found + later + [Attack(id=f"kill:{n.id}", killed=[n.id], question=plain(n.label)) for n in graph.nodes if kind[n.id] not in listed]


def plain(label: str) -> str:
    return f"One copy of your {label} just failed. What do users see, and why?"


def report(built: Interview, level: Literal["beginner", "experienced"]) -> list[dict]:
    """What the scorecard lists: each point, how much it matters, and the guided step that teaches it."""
    return [{"id": p.id, "name": p.name, "priority": p.priority, "step": p.step, "number": steps()[p.step], "first": p.first or ""}
            for p in points_for(built, level)]


@cache
def interview(problem_id: str) -> Interview:
    return Interview.model_validate_json((packs.CONTENT / problem_id / "interview.json").read_text())


def fingerprint(built: Interview) -> str:
    part = {"interview": built.model_dump(mode="json"), "earlier": practice_run.fingerprint(practice_run.run_lesson(built.id)) if guided(built.id) else packs.fingerprint(packs.load_pack(built.id), "requirements")}
    return hashlib.sha256(json.dumps(part, sort_keys=True).encode()).hexdigest()


def approved(built: Interview) -> bool:
    return packs._approvals(built.id).get("interview", {}).get("fingerprint") == fingerprint(built)


def review(built: Interview) -> str:
    known, counts = values(built), {level: len(points_for(built, level)) for level in ("beginner", "experienced")}
    title = ALL[built.id].title
    lines = [f"# {title}: what the interviewer asks", "",
             f"**Status: {'approved' if approved(built) else 'waiting for the owner'}.** "
             "Made by `python -m app.interview review`. Change `interview.json`, not this file.", "",
             "## The opening", "", "The learner goes from requirements to a sized design. Nothing is marked here. What they say counts later, so a point they cover isn't asked again. They can skip any of these.", "",
             *(line for o in prompts(built) for line in (f"**{o['name']}: \"{o['ask']}\"**", "", f"- **Hint:** {o['hint']}", f"- **Bigger hint:** {o['bigger_hint']}", f"- **Our answer:** {o['answer']}", "")),
             "When they clarify, the interviewer answers with what you approved in the requirements. Beginners can pick from the same questions:", "",
             *(f"- {c['question']} *{c['answer']}*" for c in clarifying(built)), "",
             "## The follow-up questions", "",
             f"The learner leads. Then the interviewer asks up to {ROUNDS} follow-up questions, about the first points in this list that they missed or left vague. "
             f"Beginners can be asked about {counts['beginner']} points, and experienced learners about {counts['experienced']}.", "",
             "A point is **covered** when the answer says everything it needs, and **vague** when it says only some of it.", "",
             "## The order", "", "| | Point | Practise | Why it is here |", "|---|---|---|---|"]
    for number, p in enumerate(built.points, 1):
        lines.append(f"| {number} | **{p.name}**{' (experienced only)' if p.experienced else ''}<br>{PRIORITIES[p.priority]} | Step {steps()[p.step]}: {p.step}{f'<br>Beginners: step {steps()[p.beginner_step]}, {p.beginner_step}' if p.beginner_step else ''}{f'<br>{p.first}' if p.first else ''} | {p.why} |")
    for number, p in enumerate(built.points, 1):
        w = words(p, known)
        if number == 1 or built.points[number - 2].priority != p.priority:
            lines += ["", f"## {PRIORITIES[p.priority]}"]
        lines += ["", f"### {number}. {p.name}{' (experienced only)' if p.experienced else ''}", "", f"**\"{w['ask']}\"**", "", "A good answer says:",
                  *(f"- {n['text']}{' (experienced only)' if n['experienced'] and not p.experienced else ''}" for n in w["needs"]),
                  *(["", "Also right:", *(f"- {t}" for t in w["also_right"])] if w["also_right"] else []),
                  "", "Not enough:", *(f"- {t}" for t in w["not_enough"]),
                  "", f"- **Hint:** {w['hint']}", f"- **Bigger hint:** {w['bigger_hint']}", f"- **Our answer:** {w['answer']}"]
    lines += ["", "## Attacks", "",
              "The simulator still proves what breaks, and we ask only about attacks that break the design. The ones that break the most critical flow come first, then we follow the order below. If nothing breaks it, the last challenge is 50 times the traffic, as today. "
              "A design that can't handle an ordinary day faces that first, as today. Components not listed here come last. "
              "If the extra traffic alone does most of the damage, we don't also fail a component. "
              "We don't add traffic to a design that can't handle an ordinary day.", "",
              "**Flows, most critical first**", "", *(f"{n}. **{f.name}:** {f.why}" for n, f in enumerate(built.flows, 1)),
              "", "| | Attack | We ask | Why it is here |", "|---|---|---|---|"]
    for number, a in enumerate(built.attacks, 1):
        label = {"service": "app server"}.get(a.kill, a.kill.replace("_", " ")) if a.kill else ""
        lines.append(f"| {number} | {' and '.join([*([f'{a.times} times peak traffic'] if a.times else []), *([f'one {label} fails'] if a.kill else [])]).capitalize()} | {question(a, built.id, label)} | {a.why} |")
    return "\n".join(lines) + "\n"


def main(args: list[str]) -> None:
    if len(args) != 2 or args[0] not in ("review", "approve"):
        raise SystemExit(__doc__)
    built, folder = interview(args[1]), packs.CONTENT / args[1]
    if args[0] == "approve":
        saved = packs._approvals(args[1]) | {"interview": {"fingerprint": fingerprint(built), "date": date.today().isoformat()}}
        (folder / "approval.json").write_text(json.dumps(saved, indent=2) + "\n")
    (folder / "REVIEW-INTERVIEW.md").write_text(review(built))
    print(f"{'Approved' if args[0] == 'approve' else 'Wrote'} the interview for {args[1]}.")


if __name__ == "__main__":
    main(sys.argv[1:])
