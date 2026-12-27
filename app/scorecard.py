"""The scorecard. Prism scores each skill and picks which of the learner's own sentences shows it best.

The simulator supplies the facts, and our code checks what Prism sends back. Prism only returns the number of a
sentence, never text, so a quote is always something the learner really said.
"""
import os
import re

from pydantic import BaseModel, Field

from .attacks import HOLDS
from .graph import Graph
from .interpreter import mode, sarvam_failure
from .judge import MODEL, JudgeError, facts
from .problems import Problem
from .simulate import simulate

MAX_TEXT = 300  # characters of each thing said that are sent to Prism
MAX_QUOTES = 60
UNFIXED = 2  # the most a skill can score while an attack of its kind still breaks the design

# Levels are lowest first. The learner sees the one they reached, so keep them plain: they are also translated.
SKILLS = {
    "requirements": ("Requirements", "how well the learner says, in their own words, what users need from the system (see "
                     "problem.needs; naming parts such as a cache or a database is not saying a need)", [
        "Does not say what the system must do.",
        "Mentions one need, without linking it to the design.",
        "Covers some of the main needs.",
        "Covers most of the needs and links them to parts of the design.",
        "Covers the needs clearly and says what matters most, such as speed or heavy reading."]),
    "structure": ("Structure", "how well the parts in final_design fit together and suit the problem", [
        "There is no design that works yet.",
        "Names some parts, but the path of a request is not clear.",
        "The main path works, but an important part is missing or its job is unclear.",
        "The path of a request is clear, and the parts fit the problem.",
        "Every part has a clear job, and the choices fit the needs of the problem."]),
    "scaling": ("Scaling", "how well the learner handles the attacks with more traffic", [
        "Does not say what more traffic would do.",
        "Knows that more traffic causes trouble, but not where.",
        "Finds the part that gets overloaded, but the fix is missing or does not work.",
        "Finds the overloaded part and makes a change that helps.",
        "Explains the limit, fixes it, and knows which part would struggle next."]),
    "failures": ("Failure handling", "how well the learner handles the attacks where a part dies", [
        "Does not say what happens when a part fails.",
        "Knows something goes wrong, but not what users would see.",
        "Says what users would see, but the reason or the fix is missing.",
        "Explains what fails and why, and makes a change that helps.",
        "Explains the failure, fixes it, and knows the cost or limit of the fix."]),
    "explanation": ("Explanation", "how clearly the learner gives reasons in learner_words", [
        "Gives no reasons, only names of parts or very short answers.",
        "Gives a reason now and then, but it is hard to follow.",
        "Gives reasons for some answers, in simple steps.",
        "Gives a clear reason for most answers.",
        "Gives a clear reason every time and compares the options."]),
}
UNTESTED = {
    "scaling": "Not tested yet. Face an attack with more traffic.",
    "failures": "Not tested yet. Face an attack where a part dies.",
}
TIPS = {
    "requirements": "Before you name any parts, say what the system must do and how many people will use it.",
    "structure": "Follow one request from the user to the database, and say what each part does.",
    "scaling": "Practise the traffic attacks. For each part, say how much it can handle and what you would add.",
    "failures": "Choose any part and ask what happens if it dies. Then add a spare copy and try the attack again.",
    "explanation": "Always say why. After each answer, add one more sentence that gives your reason.",
}
ALL_GOOD = "You did well on every skill. Try the other problem next, or explain this design to a friend."
LINES = {*(level for _, _, levels in SKILLS.values() for level in levels), *UNTESTED.values()}


class Fix(BaseModel):
    said: str = Field(min_length=1, max_length=1000)
    graph: Graph  # the design after this fix


class Round(BaseModel):
    traffic: float = Field(default=1, ge=1, le=100)
    killed: list[str] = Field(default_factory=list, max_length=30)
    graph: Graph  # the design that was attacked
    answer: str = Field(min_length=1, max_length=1000)
    fixes: list[Fix] = Field(default_factory=list, max_length=3)

    @property
    def skill(self) -> str:
        return "failures" if self.killed else "scaling"


class SkillScore(BaseModel):
    id: str
    name: str
    score: int | None  # 0 to 4, or None if nothing tested it
    level: str
    quote: str = ""  # the learner's exact words


class Scorecard(BaseModel):
    skills: list[SkillScore]
    tip: str


def sentences(text: str) -> list[str]:
    parts = (p.strip() for p in re.split(r"(?<=[.!?।])\s+|\n", text[:MAX_TEXT]))
    return [p for p in parts if len(p) > 3]


def evidence(problem: Problem, graph: Graph, said: list[str], rounds: list[Round]) -> tuple[dict, dict, set]:
    """What Prism reads, the learner's sentences by id, and the skills with an attack that still breaks the design."""
    def rate(g: Graph, r: Round) -> float:
        return simulate(g, base_rps=problem.normal_rps, traffic=r.traffic, killed=r.killed).success_rate

    words = [("describing the design", s) for text in said for s in sentences(text)]
    history, unfixed = [], set()
    for number, r in enumerate(rounds, 1):
        words += [(f"answering attack {number}", s) for s in sentences(r.answer)]
        words += [(f"fixing attack {number}", s) for fix in r.fixes for s in sentences(fix.said)]
        result = simulate(r.graph, base_rps=problem.normal_rps, traffic=r.traffic, killed=r.killed)
        after = rate(r.fixes[-1].graph, r) if r.fixes else result.success_rate
        if after < HOLDS:
            unfixed.add(r.skill)
        history.append({"number": number, **facts(r.graph, result, r.traffic, r.killed),
                        "after_the_learners_fix": f"{after:.0%} of requests succeed." if r.fixes else "No fix was tried."})
    quotes = {f"w{i}": pair for i, pair in enumerate(words[-MAX_QUOTES:], 1)}
    label = {n.id: n.label for n in graph.nodes}
    normal = simulate(graph, base_rps=problem.normal_rps).success_rate
    state = {
        "problem": {"task": problem.brief, "needs": problem.needs},
        "final_design": {"parts": [f"{n.label} ({n.type}), copies: {n.replicas}" for n in graph.nodes],
                         "connections": [f"{label[e.source]} to {label[e.target]}" for e in graph.edges],
                         "on_a_normal_day": f"{normal:.0%} of requests succeed."},
        "attacks": history,
        "learner_words": [{"id": i, "when": when, "text": text} for i, (when, text) in quotes.items()],
    }
    return state, {i: text for i, (_, text) in quotes.items()}, unfixed


def questions(skills: list[str], quotes: dict) -> dict:
    asked = {}
    for skill in skills:
        _, about, levels = SKILLS[skill]
        asked[f"{skill}_score"] = {
            "type": "score", "criteria": levels,
            "instructions": f"Rate {about}. Judge only what learner_words and the facts show. Do not fill in anything "
                            "the learner left out. learner_words may mix English with an Indian language."}
        asked[f"{skill}_quote"] = {
            "type": "choice", "criteria": {**dict.fromkeys(quotes), "none": "No entry is about this."},
            "instructions": f"Which entry in learner_words is the best evidence of {about}?"}
    return asked


def score(problem: Problem, graph: Graph, said: list[str], rounds: list[Round]) -> Scorecard:
    if mode() != "sarvam":
        raise JudgeError("Scores need a Sarvam key.", 503)
    state, quotes, unfixed = evidence(problem, graph, said, rounds)
    tested = [s for s in SKILLS if s not in UNTESTED or any(r.skill == s for r in rounds)]
    from sarvamai import SarvamAI

    client = SarvamAI(api_subscription_key=os.environ["SARVAM_API_KEY"], timeout=60)
    try:
        answers = client.decisions.create(model=MODEL, state=state, questions=questions(tested, quotes)).answers
        found = {s: (float(answers[f"{s}_score"].score), answers[f"{s}_quote"].choice) for s in tested}
    except Exception as error:
        # Log no response body: it could contain the learner's words.
        print(f"Prism call failed: {type(error).__name__} status={getattr(error, 'status_code', None)}")
        raise JudgeError(sarvam_failure(error)) from error

    skills = []
    for skill, (name, _, levels) in SKILLS.items():
        if skill not in found:
            skills.append(SkillScore(id=skill, name=name, score=None, level=UNTESTED[skill]))
            continue
        value, quote = found[skill]
        points = min(max(int(value + 0.5), 0), UNFIXED if skill in unfixed else len(levels) - 1)
        skills.append(SkillScore(id=skill, name=name, score=points, level=levels[points],
                                 quote=quotes.get(quote, "") if points else ""))  # 0 means there is no evidence
    weakest = min((s for s in skills if s.score is not None), key=lambda s: s.score)
    return Scorecard(skills=skills, tip=TIPS[weakest.id] if weakest.score < 4 else ALL_GOOD)
