"""How-to pages: when a concept is needed, the options, what each costs, and how to check it works.

Learners see a page only after the owner approves it. To look at pages that are still waiting:
    GUIDE_PREVIEW=1 uvicorn app.main:app --port 8001
    python -m app.guide approve caching     (only the owner runs this)
"""
import hashlib
import json
import os
import sys
from datetime import date
from functools import cache
from typing import Literal, get_args

from pydantic import Field, model_validator

from .packs import (CATALOGUE, CONTENT, Assumption, Calculation, Pack, Source, Strict, amount, concept_numbers, fill,
                    is_approved, load_pack, topics, work_out)

SHAPES = get_args(Pack.model_fields["shape"].annotation)
SHAPE_EXAMPLES = {"lookup": "URL shortener", "feed": "Twitter", "realtime": "chat", "transaction": "payments, bookings",
                  "media": "videos, photos", "search": "web search", "pipeline": "click reports", "platform": "rate limiter"}


class Path(Strict):
    name: str
    steps: list[str] = Field(min_length=2)
    ms: str  # the name of a number in the maths


class Table(Strict):
    """The same formulas worked out for several values, so a learner can see the trend."""
    varies: str
    name: str
    values: list[float]
    columns: list[Calculation]


class Maths(Strict):
    intro: str
    assumptions: list[Assumption]
    calculations: list[Calculation]
    table: Table
    lesson: str


class Way(Strict):
    name: str
    how: str
    choose_when: str
    problem: str
    sources: list[str] = []


class Choice(Strict):
    question: str
    note: str
    options: list[Way] = Field(min_length=2)


class ForShape(Strict):
    shape: Literal[SHAPES]
    start_with: str
    because: str
    careful: str


class Trouble(Strict):
    what: str
    users_see: str
    fix: str
    sources: list[str] = []


class Mistake(Strict):
    said: str
    truth: str


class Answer(Strict):
    text: str
    right: bool
    why: str


class Question(Strict):
    ask: str
    options: list[Answer] = Field(min_length=3, max_length=3)


class Explain(Strict):
    ask: str
    good_answer: list[str] = Field(min_length=2)


class Page(Strict):
    id: str
    title: str
    meaning: str
    example: str
    paths: list[Path]
    signs: list[str] = Field(min_length=1)
    try_first: list[str] = Field(min_length=1)
    skip_when: list[str] = Field(min_length=1)
    maths: Maths
    choices: list[Choice] = Field(min_length=1)
    by_shape: list[ForShape]
    troubles: list[Trouble] = Field(min_length=1)
    prove: list[str] = Field(min_length=1)
    mistakes: list[Mistake] = Field(min_length=1)
    quiz: list[Question] = Field(min_length=3)
    explain: Explain
    sources: list[Source]

    @model_validator(mode="after")
    def everything_adds_up(self):
        if self.id not in topics():
            raise ValueError(f"{self.id} isn't in the catalogue.")
        if [b.shape for b in self.by_shape] != list(SHAPES):
            raise ValueError(f"Cover every type of problem, in this order: {', '.join(SHAPES)}.")
        for q in self.quiz:
            if sum(o.right for o in q.options) != 1:
                raise ValueError(f"Exactly one answer must be right: {q.ask}")
        used = {s for x in [*self.troubles, *(o for c in self.choices for o in c.options)] for s in x.sources}
        if used != {s.id for s in self.sources}:
            raise ValueError(f"Sources and their use don't match: {used ^ {s.id for s in self.sources}}.")
        values = page_numbers(self)
        for path in self.paths:
            if path.ms not in values:
                raise ValueError(f"{path.ms} is never worked out.")
        return self


def page_numbers(page: Page) -> dict[str, float]:
    values = {a.id: a.value for a in page.maths.assumptions}
    for c in page.maths.calculations:
        values[c.id] = work_out(c.formula, values)
    return values


def table_rows(page: Page) -> list[list[str]]:
    table, values, rows = page.maths.table, page_numbers(page), []
    for value in table.values:
        now = values | {table.varies: value}
        cells = [round(work_out(c.formula, now), 1) for c in table.columns]  # 0.1 + 0.2 style leftovers are noise
        rows.append([f"{value:.0%}", *(f"{x:,.10g} {c.unit}".strip() for x, c in zip(cells, table.columns))])
    return rows


def load_page(page_id: str) -> Page:
    page = Page.model_validate_json((CATALOGUE / page_id / "page.json").read_text())
    if page.id != page_id:
        raise ValueError(f"The page in {page_id} calls itself {page.id}.")
    return page


def _fingerprint(page: Page) -> str:
    return hashlib.sha256(json.dumps(page.model_dump(mode="json"), sort_keys=True).encode()).hexdigest()


def page_approved(page: Page) -> bool:
    file = CATALOGUE / page.id / "approval.json"
    return file.exists() and json.loads(file.read_text()).get("fingerprint") == _fingerprint(page)


def approve_page(page_id: str) -> None:
    saved = {"fingerprint": _fingerprint(load_page(page_id)), "date": date.today().isoformat()}
    (CATALOGUE / page_id / "approval.json").write_text(json.dumps(saved, indent=2) + "\n")


def _preview() -> bool:
    return os.environ.get("GUIDE_PREVIEW") == "1"


def _page_ids() -> list[str]:
    return sorted(p.parent.name for p in CATALOGUE.glob("*/page.json"))


@cache
def _load_all() -> dict[str, Page]:
    return {i: load_page(i) for i in _page_ids()}


@cache
def _packs() -> list[Pack]:
    return [load_pack(p.parent.name) for p in sorted(CONTENT.glob("*/pack.json"))]


def available() -> list[dict]:
    return [{"id": p.id, "title": p.title} for p in _load_all().values() if _preview() or page_approved(p)]


def in_problems(page_id: str) -> list[dict]:
    """Real examples, taken from each problem's concept map, so they can't drift apart."""
    found = []
    for pack in _packs():
        if pack.concepts and (_preview() or is_approved(pack, "concepts")):
            for use in pack.concepts.uses:
                if use.concept == page_id:
                    found.append({"problem": pack.title, "use": use.use, "why": use.why,
                                  "when": fill(use.when, concept_numbers(pack))})
    return found


def page_view(page_id: str) -> dict | None:
    """Everything the browser shows, with the numbers already worked out."""
    page = _load_all().get(page_id)  # only known names reach the disk
    if page is None or not (_preview() or page_approved(page)):
        return None
    values, view = page_numbers(page), page.model_dump(mode="json")
    for path, shown in zip(page.paths, view["paths"]):
        shown["ms"] = amount(values[path.ms], "ms")
    view["maths"] = {"intro": page.maths.intro, "lesson": page.maths.lesson,
                     "assumptions": [{"name": a.name, "value": amount(a.value, a.unit), "why": a.why} for a in page.maths.assumptions],
                     "calculations": [{"name": c.name, "value": amount(values[c.id], c.unit), "decision": c.decision}
                                      for c in page.maths.calculations],
                     "head": [page.maths.table.name, *(c.name for c in page.maths.table.columns)], "rows": table_rows(page)}
    for item in view["by_shape"]:
        item["example"] = SHAPE_EXAMPLES[item["shape"]]
    return view | {"approved": page_approved(page), "problems": in_problems(page_id)}


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "approve":
        raise SystemExit(__doc__)
    approve_page(sys.argv[2])
    print(f"Approved the page {sys.argv[2]}.")
