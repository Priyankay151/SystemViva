"""Building a design step by step. The learner decides, and our code works out what their decisions mean.

Learners can't see a problem's steps until the owner approves them. To look at them before that:
    GUIDE_PREVIEW=1 uvicorn app.main:app --port 8001
    python -m app.practice review url-shortener
    python -m app.practice approve url-shortener     (only the owner runs this)
"""
import hashlib
import json
import os
import re
import sys
from datetime import date
from functools import cache
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from . import packs
from .packs import GOALS, Calculation, Pack, Strict, ROUGH, about, design_numbers, fill, load_pack, show, work_out, working

CLOSE = 0.25  # an estimate only has to be in the right range: nobody needs 1,157.41
WORDS = {"k": 1e3, "thousand": 1e3, "lakh": 1e5, "lakhs": 1e5, "m": 1e6, "mn": 1e6, "million": 1e6, "crore": 1e7,
         "crores": 1e7, "b": 1e9, "bn": 1e9, "billion": 1e9, "t": 1e12, "tn": 1e12, "trillion": 1e12}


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


class Trap(Strict):
    """A common slip. If the learner's answer matches it, we can say exactly what happened."""
    formula: str
    say: str


class Rule(Strict):
    """What a number means depends on the learner's own numbers, so both sides are written."""
    amount: str
    limit: str
    within: str
    near: str = ""  # said when it is just over the limit, because the numbers are guesses
    over: str


class Task(Strict):
    id: str  # one of the pack's calculations
    ask: str
    hints: list[str] = Field(min_length=2, max_length=2)
    traps: list[Trap]
    guided: bool  # beginners do these; the rest are worked out for them
    says: str
    rule: Rule | None


class Steps(Strict):
    id: str
    features: list[Feature]
    features_write: str
    goals: list[GoalQuestion]
    goals_write: Write
    numbers: list[Calculation]
    inputs: list[Input]
    tasks: list[Task]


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
        ours = {a.id: a.value for a in [*r.assumptions, *self.pack.designs.assumptions]}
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
        if not {t.id for t in s.tasks} <= {c.id for c in r.calculations}:
            wrong.append("A task must be one of the pack's calculations.")
        if wrong:
            raise ValueError(" ".join(wrong))
        values = values_for(self, {})
        for g in s.goals:
            for o in g.options:
                fill(o.effect, values)
        for t in s.tasks:
            for text in (t.ask, t.says, *t.hints, *(x.say for x in t.traps), *((t.rule.within, t.rule.near, t.rule.over) if t.rule else ())):
                fill(text, values)
            for trap in t.traps:
                if near(work_out(trap.formula, values), values[t.id]):
                    raise ValueError(f"{t.id}: a common slip is the same as the right answer.")
        return self


class Checked(BaseModel):
    right: bool
    say: str


def near(a: float, b: float, within: float = CLOSE) -> bool:
    return abs(a - b) <= within * abs(b)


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


def meaning(task: Task, values: dict[str, float]) -> str:
    if not task.rule:
        return fill(task.says, values)
    share = work_out(task.rule.amount, values) / work_out(task.rule.limit, values)
    return fill(task.rule.within if share <= 1 else task.rule.near if task.rule.near and share <= ROUGH else task.rule.over, values)


def _inside(name: str) -> str:
    """A name as it reads inside a sentence. QPS and URLs keep their capitals."""
    return " ".join(w if w.isupper() or w == "URLs" else w.lower() for w in name.split())


def tasks(lesson: Lesson, assumptions: dict[str, float]) -> list[dict]:
    values, r = values_for(lesson, assumptions), lesson.pack.requirements
    name = {i.id: _inside(i.name) for i in [*r.assumptions, *r.calculations]}
    calculation = {c.id: c for c in r.calculations}
    return [{"id": t.id, "name": calculation[t.id].name, "ask": fill(t.ask, values), "guided": t.guided,
             "hints": [fill(h, values) for h in t.hints], "working": working(calculation[t.id].formula, values, name),
             "answer": f"{about(values[t.id])} {calculation[t.id].unit}", "meaning": meaning(t, values)}
            for t in lesson.steps.tasks]


def read_number(text: str) -> float:
    """Reads "3,472", "3.5k", "1.8 billion", "2 lakh" or a sum such as "1000000 / 86400"."""
    text = text.lower().replace(",", "").replace("×", "*").replace("÷", "/").strip()
    if re.fullmatch(r"[\d.\s*/+()-]+", text) and re.search(r"\d\s*[*/+-]", text) and "**" not in text:
        try:
            return float(work_out(text, {}))
        except (SyntaxError, ValueError, ZeroDivisionError, OverflowError, RecursionError):
            raise ValueError("I can't read that sum. Type one number.") from None
    found = re.findall(r"(\d+(?:\.\d+)?|\.\d+)\s*([a-z]*)", text)
    if len(found) != 1 or "-" in text:
        raise ValueError("Type one number, such as 3,500 or 1.8 billion.")
    digits, word = found[0]
    return float(digits) * WORDS.get(word, 1e3 if word == "tb" else 1)  # sizes are asked for in GB


def check(lesson: Lesson, assumptions: dict[str, float], task_id: str, answer: str) -> Checked:
    task = next((t for t in lesson.steps.tasks if t.id == task_id), None)
    if task is None:
        raise ValueError("There is no such question.")
    values, given = values_for(lesson, assumptions), read_number(answer)
    right = values[task_id]
    if near(given, right):
        return Checked(right=True, say=meaning(task, values))
    for trap in task.traps:
        if near(given, work_out(trap.formula, values), 0.1):  # naming a mistake needs a closer match than being right
            return Checked(right=False, say=fill(trap.say, values))
    for zeros in range(1, 13):
        for factor, word in ((10 ** zeros, "big"), (10 ** -zeros, "small")):
            if near(given, right * factor):
                return Checked(right=False, say=f"The digits are right, but it's {show(10 ** zeros)} times too {word}. Check the zeros.")
    return Checked(right=False, say=f"Not yet. That's too {'high' if given > right else 'low'}.")


def view(lesson: Lesson) -> dict:
    """What the browser needs to show the steps. Answers to the sums come separately."""
    r, s, values = lesson.pack.requirements, lesson.steps, values_for(lesson, {})
    known = {a.id: a for a in r.assumptions}
    return {
        "id": s.id, "title": lesson.pack.title, "goal": r.goal, "approved": approved(lesson),
        "clarify": [c.model_dump() for c in r.clarify],
        "features": [f.model_dump() for f in s.features], "features_write": s.features_write,
        "goals": [{"kind": g.kind, "ask": g.ask, "options": [o.model_dump() | {"effect": fill(o.effect, values)} for o in g.options]}
                  for g in s.goals],
        "focus": [f.goal for f in lesson.pack.concepts.focus],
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
    part = {"steps": built.steps.model_dump(mode="json"), "requirements": built.pack.requirements.model_dump(mode="json"),
            "assumptions": [a.model_dump(mode="json") for a in built.pack.designs.assumptions]}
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
        lines += [f"**{g.kind.capitalize()}: {g.ask}**", "", "| Option | We say | Feedback |", "|---|---|---|",
                  *(f"| {o.text} | {fits[o.fit]} | {fill(o.effect, values)} |" for o in g.options), ""]
    lines += ["## 3. Numbers", "Shown here with our own assumptions. Learners can change them, and every line follows.", ""]
    for t, shown in zip(s.tasks, tasks(built, {})):
        lines += [f"**{shown['ask']}** {shown['answer']}" + (" (beginners do this one)" if t.guided else ""), "",
                  *(f"- Hint {n}: {h}" for n, h in enumerate(shown["hints"], 1)),
                  *(f"- If they answer {show(work_out(x.formula, values))}: {fill(x.say, values)}" for x in t.traps),
                  *([f"- Within the limit: {fill(t.rule.within, values)}", f"- Over the limit: {fill(t.rule.over, values)}"]
                    if t.rule else [f"- After: {fill(t.says, values)}"]), ""]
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
