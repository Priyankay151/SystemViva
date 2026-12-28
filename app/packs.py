"""Problem packs: everything a learner is taught about one problem, checked by code and approved by the owner.

    python -m app.packs review url-shortener
    python -m app.packs approve url-shortener requirements     (only the owner runs this)

Numbers are never typed in as results. A pack holds the assumptions and the formulas, and this file works them out.
An approval stores a fingerprint of what was approved, so any later change needs approval again.
"""
import ast
import hashlib
import json
import math
import operator
import re
import sys
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .attacks import HOLDS
from .graph import Graph
from .problems import PROBLEMS
from .simulate import CAPACITY, SimResult, simulate

CONTENT = Path(__file__).resolve().parent.parent / "content"
CATALOGUE = CONTENT / "guide"
STAGES = ("requirements", "designs", "concepts")  # lessons are added here when they are built


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")  # a misspelt field is an error, not a silent gap


class Source(Strict):
    id: str
    title: str
    url: str = Field(pattern=r"^https://")
    published: str = ""
    checked: date


class Need(Strict):
    text: str
    why: str


GOALS = ("scalability", "performance", "latency", "availability", "reliability", "durability", "consistency")


class Goal(Strict):
    """A non-functional requirement. {names} in the target are filled in from the calculations."""
    kind: Literal[GOALS]
    target: str
    why: str
    changes: str  # what it decides in the design; a goal that decides nothing is only a wish


class Clarify(Strict):
    """A question a learner should ask, and how each answer changes the design."""
    question: str
    our_answer: str
    if_different: str


class Assumption(Strict):
    id: str = Field(pattern=r"^[a-z_]+$")
    name: str
    value: float = Field(gt=0)
    unit: str
    why: str


class Calculation(Strict):
    id: str = Field(pattern=r"^[a-z_]+$")
    name: str
    formula: str
    unit: str
    decision: str  # what the number changes; a number that changes nothing should be left out


class Fact(Strict):
    text: str
    source: str


class Requirements(Strict):
    goal: str
    actions: list[Need] = Field(min_length=1)
    goals: list[Goal]
    out_of_scope: list[Need] = Field(min_length=1)
    clarify: list[Clarify] = Field(min_length=1)
    assumptions: list[Assumption]
    calculations: list[Calculation]
    reality_check: list[Fact]


class Record(Strict):
    name: str
    fields: list[str]
    note: str


class Lookup(Strict):
    what: str
    how_often: str
    served_by: str


class Call(Strict):
    action: str  # the text of one of the requirements' actions
    call: str
    answers: list[str]
    note: str


class PartReason(Strict):
    part: str
    why: str
    without_it: str


class Step(Strict):
    sender: str = Field(alias="from")
    to: str
    does: str


class Trace(Strict):
    action: str
    steps: list[Step] = Field(min_length=1)


class Reason(Strict):
    """One thing a part must cope with. The number of parts is this amount divided by what one can handle."""
    what: str
    amount: str  # a formula
    one_handles: str  # a formula
    unit: str


class Size(Strict):
    part: str
    reasons: list[Reason] = Field(min_length=1)
    spares: int = Field(ge=0)


class Reference(Strict):
    id: str
    name: str
    summary: str
    traffic: float = Field(ge=1)  # sized for this many times our busiest traffic
    graph: Graph
    sizes: list[Size]
    parts: list[PartReason]
    traces: list[Trace]


class Alternative(Strict):
    id: str
    name: str
    summary: str
    traffic: float = Field(ge=1)  # sized for this many times our busiest traffic
    graph: Graph
    sizes: list[Size]
    right_when: str
    gives_up: str
    sources: list[str] = []


class Attacked(Strict):
    killed: list[str]
    traffic: float = Field(ge=1)


class Bad(Strict):
    name: str
    graph: Graph
    wrong: str
    seen_by_simulator: bool  # if not, only a question or a check can catch it
    attack: Attacked


class Option(Strict):
    """One real choice, tested against everything the requirements need from it."""
    name: str
    verdict: Literal["our choice", "also right", "possible", "wrong here"]
    answers: list[str]  # one for each thing in the decision's `must`
    choose_when: str
    problem: str
    sources: list[str] = []


class Decision(Strict):
    question: str
    choice: str
    why: str
    gives_up: str
    instead: str
    numbers: list[Calculation] = []
    must: list[str] = []  # what every option is tested against
    options: list[Option] = []
    sources: list[str] = []


class Failure(Strict):
    what: str
    users_see: str
    fix: str
    cost: str
    sources: list[str] = []


class Growth(Strict):
    when: str
    do: str
    because: str


class Watch(Strict):
    """Something to measure once it is running."""
    signal: Literal["latency", "traffic", "errors", "fullness", "copies"]
    measure: str
    act_when: str


class Threat(Strict):
    what: str
    protect: str
    cost: str
    sources: list[str] = []


class Constraint(Strict):
    text: str
    changes: str


class Running(Strict):
    watch: list[Watch] = Field(min_length=4)
    release: str
    recover: str
    cost: str


class Recap(Strict):
    choice: str
    gives_up: str
    weakness: str
    next: str


class Designs(Strict):
    assumptions: list[Assumption]
    data: list[Record] = Field(min_length=1)
    lookups: list[Lookup] = Field(min_length=1)
    apis: list[Call]
    reference: Reference
    alternatives: list[Alternative] = Field(min_length=2)
    bad: list[Bad] = Field(min_length=1)
    decisions: list[Decision] = Field(min_length=1)
    failures: list[Failure] = Field(min_length=1)
    growth: list[Growth]
    running: Running
    security: list[Threat] = Field(min_length=3)
    constraints: list[Constraint] = Field(min_length=1)
    recap: Recap


class Topic(Strict):
    """One concept in the whole catalogue. Being listed here doesn't mean a problem needs it."""
    id: str = Field(pattern=r"^[a-z-]+$")
    name: str
    group: Literal["grow", "fast", "safe", "correct", "work", "protect"]
    what: str
    need_when: str


class Use(Strict):
    """Whether this problem needs a concept. Concepts that never come up here are simply not listed."""
    concept: str
    use: Literal["now", "later", "not needed"]
    why: str
    when: str = ""  # for "later": what triggers it, with worked-out numbers as {names}
    number: Calculation | None = None


class Focus(Strict):
    goal: Literal[GOALS]
    why: str


class ConceptMap(Strict):
    focus: list[Focus] = Field(min_length=3, max_length=3)  # the goals a beginner looks at first
    uses: list[Use]


class Pack(Strict):
    id: str
    title: str
    shape: Literal["lookup", "feed", "realtime", "transaction", "media", "search", "pipeline", "platform"]
    load: list[str]
    requirements: Requirements
    designs: Designs | None = None
    concepts: ConceptMap | None = None
    sources: list[Source]

    @model_validator(mode="after")
    def everything_adds_up(self):
        known = {s.id for s in self.sources}
        missing = set().union(*(cited(self, stage) for stage in STAGES)) - known
        if missing:
            raise ValueError(f"No source called {', '.join(sorted(missing))}.")
        if [g.kind for g in self.requirements.goals] != list(GOALS):
            raise ValueError(f"The goals must be, in this order: {', '.join(GOALS)}.")
        for goal in self.requirements.goals:
            fill(goal.target, numbers(self.requirements))
        if self.designs:
            check_designs(self)
        if self.concepts:
            check_concepts(self)
        return self


_DOES = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
         ast.Pow: operator.pow}


def work_out(formula: str, values: dict[str, float]) -> float:
    """Plain arithmetic on named values. Nothing else in the formula is allowed to run."""
    def value(node: ast.AST) -> float:
        if isinstance(node, ast.BinOp) and type(node.op) in _DOES:
            left, right = value(node.left), value(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 100:
                raise ValueError("That power is too large.")
            return _DOES[type(node.op)](left, right)
        if isinstance(node, ast.Name):
            if node.id not in values:
                raise ValueError(f"{node.id} is used before it is known.")
            return values[node.id]
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return node.value
        raise ValueError(f"Not allowed in a formula: {formula}")
    return value(ast.parse(formula, mode="eval").body)


def numbers(r: Requirements, changes: dict[str, float] | None = None) -> dict[str, float]:
    """`changes` swaps in a learner's own assumptions, and everything after them follows."""
    values: dict[str, float] = {}
    for item in [*r.assumptions, *r.calculations]:
        if item.id in values:
            raise ValueError(f"{item.id} is defined twice.")
        values[item.id] = (changes or {}).get(item.id, item.value) if isinstance(item, Assumption) else work_out(item.formula, values)
    return values


def design_numbers(pack: Pack, changes: dict[str, float] | None = None) -> dict[str, float]:
    """Everything a design formula may use: the requirements' numbers, the simulator's limits and its own."""
    values = numbers(pack.requirements, changes) | {f"limit_{k}": v for k, v in CAPACITY.items() if k != "client"}
    for item in [*pack.designs.assumptions, *(n for c in pack.designs.decisions for n in c.numbers)]:
        if item.id in values:
            raise ValueError(f"{item.id} is defined twice.")
        values[item.id] = (changes or {}).get(item.id, item.value) if isinstance(item, Assumption) else work_out(item.formula, values)
    return values


def needed(reason: Reason, values: dict[str, float]) -> int:
    return math.ceil(work_out(reason.amount, values) / work_out(reason.one_handles, values))


def enough_running(need: int, total: int, up: float) -> float:
    """The share of time that at least `need` of `total` machines work, if they fail independently."""
    return sum(math.comb(total, k) * up ** k * (1 - up) ** (total - k) for k in range(need, total + 1))


def works(pack: Pack, design: "Reference | Alternative", fewer: str = "") -> float:
    """The share of opens that work. `fewer` takes one spare away from that part, to see if it was needed."""
    values, kind, total = design_numbers(pack) | {"traffic": design.traffic}, {n.id: n.type for n in design.graph.nodes}, 1.0
    for size in design.sizes:
        # Each shard needs one main copy. A lost shard only affects its own links, so shards don't multiply.
        need = 1 if kind[size.part] == "database" else max(needed(x, values) for x in size.reasons)
        total *= enough_running(need, need + size.spares - (size.part == fewer), values["server_up"])
    return total


def check_sizes(pack: Pack, design: "Reference | Alternative") -> list[str]:
    """No count in a diagram may be a guess: each must be exactly what the numbers need, plus spares that earn their place."""
    values, wrong = design_numbers(pack) | {"traffic": design.traffic}, []
    if sorted(s.part for s in design.sizes) != sorted(n.id for n in design.graph.nodes if n.type != "client"):
        return [f"Every part of {design.name} needs its size explained."]
    for size in design.sizes:
        n, need = design.graph.node(size.part), max(needed(x, values) for x in size.reasons)
        drawn, right = (n.shards, n.replicas), (need, 1 + size.spares) if n.type == "database" else (1, need + size.spares)
        if drawn != right:
            wrong.append(f"{design.name}: {n.label} is drawn as {drawn} but the numbers say {right} (shards, copies).")
        if works(pack, design, fewer=size.part) >= values["target"]:
            wrong.append(f"{design.name}: {n.label} has a spare it doesn't need.")
    if works(pack, design) < values["target"]:
        wrong.append(f"{design.name} misses the target: {works(pack, design):.4%}.")
    return wrong


def fill(text: str, values: dict[str, float]) -> str:
    """Puts worked-out numbers into a sentence, so the text and the maths can't disagree."""
    def number(match: re.Match) -> str:
        if match[1] not in values:
            raise ValueError(f"{match[1]} is used in a sentence but never worked out.")
        value = values[match[1]]
        return f"{value:.2g}" if value < 10 else show(value)  # "about 5.479 years" claims too much
    return re.sub(r"\{([a-z_]+)\}", number, text)


def run(pack: Pack, graph: Graph, traffic: float = 1, killed: list[str] | None = None) -> SimResult:
    return simulate(graph, PROBLEMS[pack.id].actions, traffic, killed)


def check_designs(pack: Pack) -> None:
    """The things about a design that code can prove. Whether it is well explained is for a person to judge."""
    d, wrong = pack.designs, []
    actions = {a.text for a in pack.requirements.actions}
    parts = {n.id for n in d.reference.graph.nodes}
    joined = {(e.source, e.target) for e in d.reference.graph.edges}
    if {c.action for c in d.apis} != actions:
        wrong.append("Every action needs an API call.")
    if {t.action for t in d.reference.traces} != actions:
        wrong.append("Every action needs a trace.")
    if {p.part for p in d.reference.parts} != {n.id for n in d.reference.graph.nodes if n.type != "client"}:
        wrong.append("Every part needs a reason, and only parts in the diagram.")
    for trace in d.reference.traces:
        for s in trace.steps:
            # An answer goes back the way the request came, so the last step may skip the parts in between.
            back = s is trace.steps[-1] and s.to in parts and s.sender in parts
            if not ((s.sender, s.to) in joined or (s.to, s.sender) in joined or back):
                wrong.append(f"{trace.action} There is no connection between {s.sender} and {s.to}.")
    for design in [d.reference, *d.alternatives]:
        wrong += check_sizes(pack, design)
        for killed in [[], *([n.id] for n in design.graph.nodes if n.type != "client")]:
            if run(pack, design.graph, design.traffic, killed).success_rate < HOLDS:
                wrong.append(f"{design.name} fails at {design.traffic:g} times the traffic with {killed or 'nothing'} killed.")
    for c in d.decisions:
        if any(len(o.answers) != len(c.must) for o in c.options):
            wrong.append(f"{c.question} Every option needs one answer for each need.")
        if c.options and [o.verdict for o in c.options].count("our choice") != 1:
            wrong.append(f"{c.question} Exactly one option must be our choice.")
    for bad in d.bad:
        fails = run(pack, bad.graph, bad.attack.traffic, bad.attack.killed).success_rate < HOLDS
        if fails != bad.seen_by_simulator:
            wrong.append(f"The simulator {'fails' if fails else 'passes'} the bad design {bad.name}.")
    if wrong:
        raise ValueError(" ".join(wrong))


def topics() -> dict[str, Topic]:
    return {t["id"]: Topic.model_validate(t) for t in json.loads((CATALOGUE / "topics.json").read_text())}


def concept_numbers(pack: Pack) -> dict[str, float]:
    values = design_numbers(pack)
    return values | {u.number.id: work_out(u.number.formula, values) for u in pack.concepts.uses if u.number}


def check_concepts(pack: Pack) -> None:
    """Keeps a problem to the concepts it needs, and keeps the list honest about the design we drew."""
    known, uses, wrong = topics(), pack.concepts.uses, []
    if not pack.designs:
        raise ValueError("Concepts need a design to be checked against.")
    if len({u.concept for u in uses}) != len(uses):
        wrong.append("A concept is listed twice.")
    drawn, nodes = {}, pack.designs.reference.graph.nodes
    drawn["caching"] = any(n.type == "cache" for n in nodes)
    drawn["cdn"] = any(n.type == "cdn" for n in nodes)
    drawn["queues"] = any(n.type == "queue" for n in nodes)
    drawn["load-balancing"] = any(n.type == "load_balancer" for n in nodes)
    drawn["file-storage"] = any(n.type == "storage" for n in nodes)
    drawn["sharding"] = any(n.shards > 1 for n in nodes)
    drawn["copies"] = any(n.type == "database" and n.replicas > 1 for n in nodes)
    now = {u.concept for u in uses if u.use == "now"}
    wrong += [f"{i} is in our design but isn't listed as needed now." for i, is_drawn in drawn.items() if is_drawn and i not in now]
    for u in uses:
        if u.concept not in known:
            wrong.append(f"{u.concept} isn't in the catalogue.")
        if u.use == "now" and drawn.get(u.concept) is False:
            wrong.append(f"{u.concept} is listed as needed now but isn't in our design.")
        if bool(u.when) != (u.use == "later"):
            wrong.append(f"{u.concept}: say when it is needed if, and only if, it is for later.")
        fill(u.when, concept_numbers(pack))
    if sum(u.use == "not needed" for u in uses) > 4:
        wrong.append("List at most 4 concepts as not needed: only the ones people really add by mistake.")
    if wrong:
        raise ValueError(" ".join(wrong))


def first_limit(pack: Pack, graph: Graph) -> tuple[float, str]:
    """How many times normal traffic the design survives, and the part that fails first."""
    low, high = 1.0, 100.0
    for _ in range(30):
        middle = (low + high) / 2
        low, high = (middle, high) if run(pack, graph, middle).success_rate >= HOLDS else (low, middle)
    label = {n.id: n.label for n in graph.nodes}
    nodes = run(pack, graph, high).nodes
    return low, label[max((i for i in nodes if nodes[i].capacity), key=lambda i: nodes[i].load / nodes[i].capacity)]


def load_pack(pack_id: str) -> Pack:
    pack = Pack.model_validate_json((CONTENT / pack_id / "pack.json").read_text())
    if pack.id != pack_id:
        raise ValueError(f"The pack in {pack_id} calls itself {pack.id}.")
    return pack


def cited(pack: Pack, stage: str) -> set[str]:
    if stage == "requirements":
        return {f.source for f in pack.requirements.reality_check}
    if stage == "concepts":
        return set()
    d = pack.designs
    return {s for item in [*d.alternatives, *d.decisions, *d.failures, *d.security, *(o for c in d.decisions for o in c.options)]
            for s in item.sources} if d else set()


def fingerprint(pack: Pack, stage: str) -> str:
    """Covers the sources this part uses, because changing one changes what was approved."""
    used = cited(pack, stage)
    part = {"stage": getattr(pack, stage).model_dump(mode="json", by_alias=True), "sources": [s.model_dump(mode="json") for s in pack.sources if s.id in used]}
    if stage == "designs":  # designs answer the requirements, so new requirements mean looking at them again
        part["requirements"] = pack.requirements.model_dump(mode="json")
    return hashlib.sha256(json.dumps(part, sort_keys=True).encode()).hexdigest()


def _approvals(pack_id: str) -> dict:
    file = CONTENT / pack_id / "approval.json"
    return json.loads(file.read_text()) if file.exists() else {}


def is_approved(pack: Pack, stage: str) -> bool:
    return _approvals(pack.id).get(stage, {}).get("fingerprint") == fingerprint(pack, stage)


def approve(pack_id: str, stage: str) -> None:
    if stage not in STAGES:
        raise ValueError(f"Choose one of: {', '.join(STAGES)}.")
    pack, saved = load_pack(pack_id), _approvals(pack_id)
    if getattr(pack, stage) is None:
        raise ValueError(f"There are no {stage} to approve yet.")
    saved[stage] = {"fingerprint": fingerprint(pack, stage), "date": date.today().isoformat()}
    (CONTENT / pack_id / "approval.json").write_text(json.dumps(saved, indent=2) + "\n")


def show(number: float) -> str:
    """Rounded for reading: false precision would suggest we know more than we do."""
    for size, word in ((1e12, " trillion"), (1e9, " billion"), (1e6, " million")):
        if number >= size:
            return f"{number / size:.4g}{word}"
    return f"{number:,.0f}" if number >= 1000 or number == int(number) else f"{number:.4g}"


def amount(number: float, unit: str) -> str:
    """A share such as 0.99 "of the time" reads better as 99% of the time."""
    return f"{number * 100:.3g}% {unit}" if unit.startswith("of ") and number < 1 else f"{show(number)} {unit}"


def _links(pack: Pack) -> dict[str, str]:
    return {s.id: f"[{s.title}]({s.url})" + (f", {s.published}" if s.published else "") for s in pack.sources}


def working(formula: str, values: dict[str, float], name: dict[str, str]) -> str:
    words = "".join(name.get(w, w) for w in _tokens(formula))
    filled = "".join(show(values[w]) if w in values else w for w in _tokens(formula))
    words, filled = (re.sub(r"(?<![\w.,])\d{4,}(?![\w.])", lambda n: show(float(n[0])), x) for x in (words, filled))  # 1000000000 is hard to read
    return " = ".join(x.replace("**", "to the power of").replace("*", "×").replace("/", "÷") for x in dict.fromkeys((words, filled)))


def picture(graph: Graph) -> list[str]:
    def text(n) -> str:
        counts = ([f"{n.shards} shards"] if n.shards > 1 else []) + (
            [("each with " if n.shards > 1 else "") + "1 main, 1 standby" if n.standby and n.replicas == 2 else f"{n.replicas} copies"] if n.replicas > 1 else [])
        return n.label + (f"<br/>{', '.join(counts)}" if counts else "")
    return ["```mermaid", "flowchart LR", *(f'    {n.id}["{text(n)}"]' for n in graph.nodes),
            *(f"    {e.source} --> {e.target}" for e in graph.edges), "```"]


def review_designs(pack: Pack) -> str:
    d, link = pack.designs, _links(pack)
    label = {n.id: n.label for n in d.reference.graph.nodes}

    def cite(ids: list[str]) -> str:
        return f" ({'; '.join(link[i] for i in ids)})" if ids else ""

    values = design_numbers(pack)
    name = {i.id: i.name.lower() for i in [*pack.requirements.assumptions, *pack.requirements.calculations, *d.assumptions,
                                          *(n for c in d.decisions for n in c.numbers)]}
    name |= {f"limit_{k}": f"what one {k.replace('_', ' ')} handles" for k in CAPACITY}

    def tested(design) -> list[str]:
        """How many of each part, with the working, then what the simulator says."""
        v, up, out = values | {"traffic": design.traffic}, values["server_up"], []
        out += [f"#### How many of each, for {design.traffic:g} times our busiest traffic" if design.traffic > 1
                else "#### How many of each, for our busiest traffic", "",
                "| Part | What it must cope with | Needed | Spare | Total |", "|---|---|---|---|---|"]
        chances = []
        for s in design.sizes:
            n, need = design.graph.node(s.part), max(needed(x, v) for x in s.reasons)
            why = "<br/>".join(f"{x.what}: {show(work_out(x.amount, v))} ÷ {show(work_out(x.one_handles, v))} {x.unit} = "
                               f"{work_out(x.amount, v) / work_out(x.one_handles, v):.2f}, so {needed(x, v)}" for x in s.reasons)
            sharded = n.type == "database" and need > 1
            total = f"{need} shards × {n.replicas} copies = {need * n.replicas}" if sharded else str(n.replicas)
            out.append(f"| {n.label} | {why} | {need} | {s.spares}{' for each shard' if sharded else ''} | **{total}** |")
            each = 1 if n.type == "database" else need
            chances.append((n.label, 1 - enough_running(each, each + s.spares, up), 1 - enough_running(each, each + s.spares - 1, up)))
        out += ["", f"**Why these spares?** We assume each server works {up:.0%} of the time. This is how often too few would be running:", "",
                "| Part | With one spare fewer | With these spares |", "|---|---|---|",
                *(f"| {label} | {fewer:.2%} | {these:.3%} |" for label, these, fewer in chances), "",
                f"Together, enough parts are running **{works(pack, design):.2%}** of the time. The target is {values['target']:.1%}. "
                "Taking one spare away from any part would miss it. This leaves out the minute or two a standby needs to take over.", ""]
        times, part = first_limit(pack, design.graph)
        return out + [f"**Simulator:** passes at this traffic, and still passes after losing any one copy. "
                      f"{part} is the first limit, at about {times:.1f} times our busiest traffic."]

    lines = [f"# {pack.title}: designs", "",
             f"**Status: {'approved' if is_approved(pack, 'designs') else 'waiting for the owner'}.** "
             "Made by `python -m app.packs review`. Change `pack.json`, not this file.", "",
             "This is **one good design, not the only right one.**", "",
             "## What the sizes are based on",
             "Number needed = the work at the busiest time ÷ what one can handle, rounded up. Then we add spares until the design "
             "meets the 99.9% target.", "", "| One of these | Handles, in our simulator |", "|---|---|",
             *(f"| {k.replace('_', ' ').replace('service', 'app server').capitalize()} | {CAPACITY[k]:,} requests a second |"
               for k in ("load_balancer", "service", "cache", "database")), "",
             "These limits are chosen for teaching. Real ones depend on the machine and the work, so a real team measures them.", "",
             "| Other assumptions | Value | Why |", "|---|---|---|",
             *(f"| {a.name} | {amount(a.value, a.unit)} | {a.why} |" for a in d.assumptions), "", "## 4. Data model"]
    for record in d.data:
        lines += [f"**{record.name}**", "", *(f"- {f}" for f in record.fields), "", record.note, ""]
    lines += ["| What we look up | How often | What makes it fast |", "|---|---|---|",
              *(f"| {x.what} | {x.how_often} | {x.served_by} |" for x in d.lookups), "", "## 5. API calls"]
    for c in d.apis:
        lines += [f"**{c.action}** `{c.call}`", "", *(f"- {a}" for a in c.answers), "", c.note, ""]
    lines += [f"## 6. High-level design: {d.reference.name}", d.reference.summary, "", *picture(d.reference.graph), "",
              *tested(d.reference), "", "| Part | Why it is there | Without it |", "|---|---|---|",
              *(f"| {label[p.part]} | {p.why} | {p.without_it} |" for p in d.reference.parts), "", "### Following each action"]
    for trace in d.reference.traces:
        lines += [f"**{trace.action}**", "",
                  *(f"{n}. {label[s.sender]} → {label[s.to]}: {s.does}" for n, s in enumerate(trace.steps, 1)), ""]
    lines.append("## 7. Choices")
    for c in d.decisions:
        lines += [f"**{c.question}** {c.choice}", "", f"- Why: {c.why}", f"- What it costs: {c.gives_up}",
                  *(f"- {n.name}: {working(n.formula, values, name)} = **{amount(values[n.id], n.unit)}**. {n.decision}" for n in c.numbers),
                  f"- Other options: {c.instead}{cite(c.sources)}", ""]
        if c.options:
            lines += [f"| Option | {' | '.join(c.must)} | Verdict |", "|---" * (len(c.must) + 2) + "|",
                      *(f"| **{o.name}** | {' | '.join(o.answers)} | {o.verdict.capitalize()} |" for o in c.options), "",
                      "| Option | Choose it when | Its problem here |", "|---|---|---|",
                      *(f"| **{o.name}** | {o.choose_when} | {o.problem}{cite(o.sources)} |" for o in c.options), ""]
    lines += ["## Other good designs", "Learners who draw one of these are not marked wrong.", ""]
    for a in d.alternatives:
        lines += [f"### {a.name}", a.summary, "", *picture(a.graph), "", *tested(a), "",
                  f"- Right when: {a.right_when}", f"- What it costs: {a.gives_up}{cite(a.sources)}", ""]
    lines += ["## 8. Failures and growth", "**What can go wrong**", "", "| What happens | What users see | What helps | What that costs |", "|---|---|---|---|",
              *(f"| {f.what} | {f.users_see}{cite(f.sources)} | {f.fix} | {f.cost} |" for f in d.failures), "",
              "**When it grows**", "", *(f"- **{x.when}:** {x.do} {x.because}" for x in d.growth), "",
              "**Designs that look fine but aren't**", "", "| Design | What is wrong | Who catches it |", "|---|---|---|"]
    for b in d.bad:
        result = run(pack, b.graph, b.attack.traffic, b.attack.killed)
        names = [n.label for n in b.graph.nodes if n.id in b.attack.killed]
        lines.append(f"| {b.name} | {b.wrong} | " + (
            f"The simulator{f', when one {names[0]} dies' if names else ''}. {result.outcome()}" if b.seen_by_simulator
            else "**Not the simulator.** We need a question for this one.") + " |")
    lines += ["", "## 9. Running it", "| Watch | What to measure | Act when |", "|---|---|---|",
              *(f"| {w.signal.capitalize()} | {w.measure} | {w.act_when} |" for w in d.running.watch), "",
              f"- **Releasing a change:** {d.running.release}", f"- **Recovering data:** {d.running.recover}",
              f"- **Cost:** {d.running.cost}", "", "## 10. Security and constraints",
              "| What could happen | How we protect against it | What that costs |", "|---|---|---|",
              *(f"| {t.what} | {t.protect}{cite(t.sources)} | {t.cost} |" for t in d.security), "",
              "| Constraint | What it changes |", "|---|---|", *(f"| {c.text} | {c.changes} |" for c in d.constraints), "",
              "## Recap: the last minute", f"- **Main choice:** {d.recap.choice}", f"- **What it gives up:** {d.recap.gives_up}",
              f"- **Known weakness:** {d.recap.weakness}", f"- **What comes next:** {d.recap.next}"]
    return "\n".join([*lines, ""])


def review_concepts(pack: Pack) -> str:
    known, values = topics(), concept_numbers(pack)
    lines = [f"# {pack.title}: which concepts it needs", "",
             f"**Status: {'approved' if is_approved(pack, 'concepts') else 'waiting for the owner'}.** "
             "Made by `python -m app.packs review`. Change `pack.json`, not this file.", "",
             "**Goals a beginner looks at first**", "", *(f"- **{f.goal.capitalize()}:** {f.why}" for f in pack.concepts.focus)]
    for use, title in (("now", "Needed now"), ("later", "Needed later"), ("not needed", "Tempting, but not needed")):
        lines += ["", f"## {title}", "| Concept | Why |" + (" When |" if use == "later" else ""), "|---" * (3 if use == "later" else 2) + "|",
                  *(f"| {known[u.concept].name} | {u.why} |" + (f" {fill(u.when, values)} |" if u.when else "")
                    for u in pack.concepts.uses if u.use == use)]
    listed = {u.concept for u in pack.concepts.uses}
    return "\n".join([*lines, "", "## Never shown for this problem",
                      ", ".join(t.name for t in known.values() if t.id not in listed) + ".", ""])


def review(pack: Pack) -> str:
    """The page the owner reads before approving."""
    r, values = pack.requirements, numbers(pack.requirements)
    link = _links(pack)
    name = {i.id: i.name.lower() for i in [*r.assumptions, *r.calculations]}

    lines = [f"# {pack.title}: requirements and numbers", "",
             f"**Status: {'approved' if is_approved(pack, 'requirements') else 'waiting for the owner'}.** "
             "Made by `python -m app.packs review`. Change `pack.json`, not this file.", "", r.goal, "",
             "## 1. Functional requirements", "**What users can do**", "", *(f"- **{n.text}** {n.why}" for n in r.actions), "",
             "**Left out on purpose**", "", *(f"- **{n.text}** {n.why}" for n in r.out_of_scope), "",
             "**Questions a learner should ask first**", "", "| Question | Our answer | If the answer were different |", "|---|---|---|",
             *(f"| {c.question} | {c.our_answer} | {c.if_different} |" for c in r.clarify), "",
             "## 2. Non-functional requirements", "| Goal | Our target | Why | What it decides |", "|---|---|---|---|",
             *(f"| **{g.kind.capitalize()}** | {fill(g.target, values)} | {g.why} | {g.changes} |" for g in r.goals), "",
             "## 3. Numbers", "**Assumptions.** These are chosen for learning. They are not facts about a real company.", "",
             "| What | Value | Why |", "|---|---|---|",
             *(f"| {a.name} | {show(a.value)} {a.unit} | {a.why} |" for a in r.assumptions), "",
             "**Calculations**", "", "| What | Working | Result | What it tells us |", "|---|---|---|---|",
             *(f"| {c.name} | {working(c.formula, values, name)} | **{show(values[c.id])} {c.unit}** | {c.decision} |" for c in r.calculations), "",
             "**Compared with the real world**", "", *(f"- {f.text} ({link[f.source]})" for f in r.reality_check), ""]
    return "\n".join(lines)


def _tokens(formula: str) -> list[str]:
    return re.findall(r"[a-z_]+|\*\*|[^a-z_]", formula)


def write_reviews(pack_id: str) -> None:
    pack, folder = load_pack(pack_id), CONTENT / pack_id
    (folder / "REVIEW.md").write_text(review(pack))
    if pack.designs:
        (folder / "REVIEW-DESIGNS.md").write_text(review_designs(pack))
    if pack.concepts:
        (folder / "REVIEW-CONCEPTS.md").write_text(review_concepts(pack))


def main(args: list[str]) -> None:
    if len(args) == 2 and args[0] == "review":
        write_reviews(args[1])
        print(f"Wrote the review pages in {CONTENT / args[1]}")
    elif len(args) == 3 and args[0] == "approve":
        approve(args[1], args[2])
        write_reviews(args[1])
        print(f"Approved the {args[2]} of {args[1]}.")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
