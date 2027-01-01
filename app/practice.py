"""Building a design step by step. The learner decides, and our code works out what their decisions mean.

Learners can't see a problem's steps until the owner approves them. To look at them before that:
    GUIDE_PREVIEW=1 uvicorn app.main:app --port 8001
    python -m app.practice review url-shortener
    python -m app.practice approve url-shortener     (only the owner runs this)
"""
import hashlib
import json
import os
import sys
from datetime import date
from functools import cache
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from . import packs
from .packs import GOALS, ROUGH, Calculation, Pack, Strict, design_numbers, fill, load_pack, rough, show, work_out, working


class Feature(Strict):
    text: str
    kind: Literal["core", "ours", "extra"]  # must have, our own choice, or fine to leave out
    note: str


class Option(Strict):
    text: str
    keep: str  # the decision in words that make sense without the question
    effect: str
    fit: Literal["ours", "fine", "poor"]
    sets: dict[str, float] = {}  # numbers this choice carries into later steps


class GoalQuestion(Strict):
    kind: Literal[GOALS]
    ask: str
    options: list[Option] = Field(min_length=3, max_length=3)


class Write(Strict):
    ask: str
    good_answer: list[str]


class Input(Strict):
    id: str
    low: float
    high: float


class Figure(Strict):
    id: str  # a calculation
    steps: list[str]  # the calculations that lead to it, shown only when the learner opens the working
    drives: str


class Skipped(Strict):
    name: str
    why: str


class Answer(Strict):
    means: Literal["within", "over", "never"]  # "never" mixes up two numbers, so it is wrong for everyone
    text: str
    say: str = ""  # only for "never"; the others use the reading's own text
    keep: str = ""  # the conclusion, in words that make sense beside the task


class Reading(Strict):
    """What a number tells you. It depends on the learner's own numbers, so every case is written."""
    id: str
    experienced: bool
    ask: str
    given: str  # the limit to judge by, shown before they answer
    amount: str
    limit: str
    within: str
    near: str  # close to the limit on either side, because the numbers are guesses
    keep_near: str
    over: str
    options: list[Answer] = Field(min_length=3, max_length=3)


class Sheet(Strict):
    figures: list[Figure] = Field(min_length=1, max_length=5)
    matter: str
    skip: list[Skipped]
    readings: list[Reading] = Field(min_length=1, max_length=5)


class Steps(Strict):
    id: str
    focus: list[Literal[GOALS]] | None = None  # the goals beginners are asked about, until the pack's concepts say so
    features: list[Feature]
    features_write: str
    goals: list[GoalQuestion]
    goals_write: Write
    numbers: list[Calculation]
    inputs: list[Input]
    sheet: Sheet


def _later(pack: Pack) -> list[packs.Assumption]:
    """Assumptions used from step 4 on. A problem whose later steps aren't written yet has none."""
    return pack.designs.assumptions if pack.designs else []


class Lesson(BaseModel):
    """The steps together with the pack they teach."""
    pack: Pack
    steps: Steps

    @model_validator(mode="after")
    def they_agree(self):
        r, s, wrong = self.pack.requirements, self.steps, []
        if [f.text for f in s.features if f.kind != "extra"] != [a.text for a in r.actions]:
            wrong.append("The features must be the pack's actions.")
        if not {f.text for f in s.features if f.kind == "extra"} <= {o.text for o in r.out_of_scope}:
            wrong.append("An extra feature must be something the pack leaves out.")
        if [g.kind for g in s.goals] != list(GOALS):
            wrong.append("Ask about every goal, in the template's order.")
        ours = {a.id: a.value for a in [*r.assumptions, *_later(self.pack)]}
        if not s.focus and not self.pack.concepts:
            wrong.append("Say which goals beginners are asked about.")
        for g in s.goals:
            chosen = [o for o in g.options if o.fit == "ours"]
            if len(chosen) != 1:
                wrong.append(f"{g.kind}: exactly one option must be ours.")
            elif any(ours.get(k) != v for k, v in chosen[0].sets.items()):
                wrong.append(f"{g.kind}: our option doesn't match the pack.")
            if any(k not in ours for o in g.options for k in o.sets):
                wrong.append(f"{g.kind} sets a number the pack doesn't have.")
        if any(not i.low <= ours.get(i.id, -1) <= i.high for i in s.inputs):
            wrong.append("Our own assumptions must be allowed too.")
        if not {x for g in s.sheet.figures for x in (g.id, *g.steps)} <= {c.id for c in [*r.calculations, *s.numbers]}:
            wrong.append("A figure must be one of the calculations.")
        if any(g.steps[-1:] != [g.id] for g in s.sheet.figures):
            wrong.append("The working must end with the figure itself.")
        for q in s.sheet.readings:
            if sorted(o.means for o in q.options) != ["never", "over", "within"] or any(bool(o.say) != (o.means == "never") or bool(o.keep) == (o.means == "never") for o in q.options):
                wrong.append(f"{q.id}: write one option for each case, and explain only the one that is never right.")
        if wrong:
            raise ValueError(" ".join(wrong))
        values = values_for(self, {})
        for g in s.goals:
            for text in (g.ask, *(o.effect for o in g.options)):
                fill(text, values)
        for q in s.sheet.readings:
            for text in (q.ask, q.given, q.within, q.near, q.keep_near, q.over, *(x for o in q.options for x in (o.say, o.keep))):
                fill(text, values)
            if self.pack.designs and work_out(q.amount, values) > work_out(q.limit, values):
                raise ValueError(f"{q.id}: our own numbers must be within the limit, as the pack's design is.")
        sheet(self, {})
        return self


def values_for(lesson: Lesson, assumptions: dict[str, float]) -> dict[str, float]:
    allowed = {i.id: i for i in lesson.steps.inputs}
    name = {a.id: a.name for a in lesson.pack.requirements.assumptions}
    for key, value in assumptions.items():
        if key not in allowed:
            raise ValueError("That number can't be changed.")
        if not allowed[key].low <= value <= allowed[key].high:  # also refuses "not a number"
            raise ValueError(f"{name[key]}: choose between {show(allowed[key].low)} and {show(allowed[key].high)}.")
    values = design_numbers(lesson.pack, assumptions)
    return values | {c.id: work_out(c.formula, values) for c in lesson.steps.numbers}


def reading(q: Reading, values: dict[str, float]) -> dict:
    """Which answer is right for these numbers. Close to a limit, the other answer is close too, never wrong."""
    share = work_out(q.amount, values) / work_out(q.limit, values)
    right, other = ("within", "over") if share <= ROUGH else ("over", "within")  # the same tolerance as the design test
    close = 1 / ROUGH <= share <= ROUGH
    say = q.near if close else q.within if right == "within" else q.over
    ask = q.ask.replace(f"about {{{q.amount}}}", "less than 1") if values.get(q.amount, 1) < 1 else q.ask
    return {"id": q.id, "experienced": q.experienced, "ask": fill(ask, values), "given": fill(q.given, values),
            "keep": fill(q.keep_near if close else next(o.keep for o in q.options if o.means == right), values), "options": [
        {"text": o.text, "fit": "ours" if o.means == right else "fine" if o.means == other and close else "poor",
         "effect": fill(o.say or say, values)} for o in q.options]}


def _inside(name: str) -> str:
    """A name as it reads inside a sentence. QPS and URLs keep their capitals."""
    return " ".join(w if w.isupper() or w == "URLs" else w.lower() for w in name.split())


def sheet(lesson: Lesson, assumptions: dict[str, float]) -> dict:
    """The whole estimate on one page. Our code does the arithmetic, and the learner says what it means."""
    values, r, s = values_for(lesson, assumptions), lesson.pack.requirements, lesson.steps
    every = {c.id: c for c in [*r.calculations, *s.numbers]}
    name = {i.id: _inside(i.name) for i in [*r.assumptions, *_later(lesson.pack), *every.values()]}
    return {"figures": [{"id": g.id, "name": every[g.id].name, "answer": f"{'less than 1' if values[g.id] < 1 else rough(values[g.id])} {every[g.id].unit}", "drives": fill(g.drives, values),
                         "working": [f"{every[x].name}: {working(every[x].formula, values, name)} = {show(values[x])} {every[x].unit}" for x in g.steps]}
                        for g in s.sheet.figures],
            "matter": s.sheet.matter, "skip": [x.model_dump() for x in s.sheet.skip], "readings": [reading(q, values) for q in s.sheet.readings]}


def view(lesson: Lesson) -> dict:
    """What the browser needs to show the steps. The estimates come separately, because they follow the learner's own numbers."""
    r, s, values = lesson.pack.requirements, lesson.steps, values_for(lesson, {})
    known = {a.id: a for a in r.assumptions}
    return {
        "id": s.id, "title": lesson.pack.title, "goal": r.goal, "approved": approved(lesson),
        "clarify": [c.model_dump() for c in r.clarify],
        "features": [f.model_dump() for f in s.features], "features_write": s.features_write,
        "goals": [{"kind": g.kind, "ask": fill(g.ask, values), "options": [o.model_dump() | {"effect": fill(o.effect, values)} for o in g.options]}
                  for g in s.goals],
        "focus": s.focus or [f.goal for f in lesson.pack.concepts.focus],
        "goals_write": s.goals_write.model_dump(),
        "inputs": [{"id": i.id, "name": known[i.id].name, "unit": known[i.id].unit, "why": known[i.id].why,
                    "value": known[i.id].value, "low": i.low, "high": i.high} for i in s.inputs]}


def _file(problem_id: str):
    return packs.CONTENT / problem_id / "practice.json"


@cache
def lesson(problem_id: str) -> Lesson:
    return Lesson(pack=load_pack(problem_id), steps=Steps.model_validate_json(_file(problem_id).read_text()))


def fingerprint(built: Lesson) -> str:
    """Covers the pack's own numbers too, because the steps teach them."""
    part = {"steps": built.steps.model_dump(mode="json", exclude_none=True), "requirements": built.pack.requirements.model_dump(mode="json"),
            "assumptions": [a.model_dump(mode="json") for a in _later(built.pack)]}
    return hashlib.sha256(json.dumps(part, sort_keys=True).encode()).hexdigest()


def approved(built: Lesson) -> bool:
    return packs._approvals(built.steps.id).get("practice", {}).get("fingerprint") == fingerprint(built)


@cache
def _has_steps(problem_id: str) -> bool:
    return any(p.parent.name == problem_id for p in packs.CONTENT.glob("*/practice.json"))  # a made-up name never reaches the disk


def ready(problem_id: str) -> bool:
    return _has_steps(problem_id) and (os.environ.get("GUIDE_PREVIEW") == "1" or approved(lesson(problem_id)))


def review(built: Lesson) -> str:
    """Everything a learner may be told, including the parts that only show after a mistake."""
    s, values = built.steps, values_for(built, {})
    fits = {"ours": "Our choice", "fine": "Also fine", "poor": "Poor fit here"}
    kinds = {"core": "Must have", "ours": "We include it", "extra": "Fine to leave out"}
    lines = [f"# {built.pack.title}: the first three steps", "",
             f"**Status: {'approved' if approved(built) else 'waiting for the owner'}.** "
             "Made by `python -m app.practice review`. Change `practice.json`, not this file.", "",
             "## 1. Functional requirements", "| Feature | We say | Feedback |", "|---|---|---|",
             *(f"| {f.text} | {kinds[f.kind]} | {f.note} |" for f in s.features), "", "## 2. Non-functional requirements"]
    for g in s.goals:
        lines += [f"**{g.kind.capitalize()}: {fill(g.ask, values)}**", "", "| Option | We say | Feedback |", "|---|---|---|",
                  *(f"| {o.text} | {fits[o.fit]} | {fill(o.effect, values)} |" for o in g.options), ""]
    shown, choice = sheet(built, {}), {"ours": "Right", "fine": "Close", "poor": "Not this one"}
    lines += ["## 3. Numbers", "One estimation sheet. Shown here with our own assumptions. Learners can change them, and every line follows.", "",
              "| Estimate | About | What it decides |", "|---|---|---|", *(f"| {g['name']} | {g['answer']} | {g['drives']} |" for g in shown["figures"]), "",
              s.sheet.matter, "", "**The working**, one click away:", "", *(f"- {x}" for x in dict.fromkeys(x for g in shown["figures"] for x in g["working"])), "",
              "**What we skip**", "", *(f"- **{x.name}:** {x.why}" for x in s.sheet.skip), ""]
    for q, now in zip(s.sheet.readings, shown["readings"]):
        lines += [f"**{now['ask']}**" + (" (experienced only)" if q.experienced else ""), "", now["given"], "", "| Option | We say | Feedback |", "|---|---|---|",
                  *(f"| {o['text']} | {choice[o['fit']]} | {o['effect']} |" for o in now["options"]), "",
                  f"- Close to the limit: {fill(q.near, values)}", f"- Over the limit: {fill(q.over, values)}", ""]
    return "\n".join(lines)


def main(args: list[str]) -> None:
    if len(args) != 2 or args[0] not in ("review", "approve"):
        raise SystemExit(__doc__)
    built, folder = lesson(args[1]), packs.CONTENT / args[1]
    if args[0] == "approve":
        saved = packs._approvals(args[1]) | {"practice": {"fingerprint": fingerprint(built), "date": date.today().isoformat()}}
        (folder / "approval.json").write_text(json.dumps(saved, indent=2) + "\n")
    (folder / "REVIEW-STEPS.md").write_text(review(built))
    print(f"{'Approved' if args[0] == 'approve' else 'Wrote'} the steps of {args[1]}.")


if __name__ == "__main__":
    main(sys.argv[1:])
