"""Checks a learner's answer with Prism. The simulator supplies the facts; Prism only compares the answer with them."""
import os
from typing import Literal

from pydantic import BaseModel

from .graph import Graph
from .interpreter import mode, sarvam_failure
from .lessons import lesson_for
from .simulate import SimResult

MODEL = "sarvam-prism"
YES = 0.5  # Prism returns the probability that the answer is yes

QUESTIONS = {
    "effect": {
        "type": "noul",
        "instructions": "Does learner_answer correctly say what users experience, compared with what_happened?",
        "criteria": {
            "true": "It says or clearly implies the right outcome for users, such as everything stopping, some "
                    "requests failing, or nothing going wrong. Exact numbers are not needed.",
            "false": "It gives the wrong outcome, does not mention the outcome, or says they do not know.",
        },
    },
    "cause": {
        "type": "noul",
        "instructions": "Does learner_answer itself state a reason, and does that reason match what_happened? "
                        "Do not fill in a reason the learner left out.",
        "criteria": {
            "true": "In the learner's own words, it names the part that really fails or gets overloaded and links it "
                    "to the outcome, or gives the real reason the design copes.",
            "false": "It only states an outcome with no reason, blames a different part, only repeats the attack, or "
                     "says they do not know.",
        },
    },
}
FEEDBACK = {  # (effect, cause)
    (True, True): ("right", "That is correct. Your answer and your reason are both right."),
    (True, False): ("partly", "That is partly correct. You know what happens to users, but you missed the real cause."),
    (False, True): ("partly", "That is partly correct. You found the cause, but not what happens to users."),
    (False, False): ("wrong", "That is not correct yet. Compare your answer with what really happened."),
}


class Verdict(BaseModel):
    verdict: Literal["right", "partly", "wrong"]
    feedback: str


class JudgeError(Exception):
    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.status = status


def facts(graph: Graph, result: SimResult, traffic: float, killed: list[str]) -> dict:
    labels = [n.label for n in graph.nodes if n.id in killed]
    attack = [f"One copy of {label} died." for label in labels] + [f"Traffic is {traffic:g} times normal."]
    return {
        "attack": " ".join(attack),
        "what_happened": {
            "outcome_for_users": f"{result.success_rate:.0%} of requests succeed and {1 - result.success_rate:.0%} fail.",
            "events": result.events,
            "lesson": lesson_for(graph, result, killed) or "The design coped.",
        },
    }


def judge(answer: str, graph: Graph, result: SimResult, traffic: float, killed: list[str]) -> Verdict:
    if mode() != "sarvam":
        raise JudgeError("Checking answers needs a Sarvam key.", 503)
    from sarvamai import SarvamAI

    client = SarvamAI(api_subscription_key=os.environ["SARVAM_API_KEY"], timeout=60)
    try:
        response = client.decisions.create(
            model=MODEL, questions=QUESTIONS,
            state={**facts(graph, result, traffic, killed), "learner_answer": answer})
        effect, cause = (response.answers[name].noul >= YES for name in ("effect", "cause"))
    except Exception as error:
        # Log no response body: it could contain the learner's words.
        print(f"Prism call failed: {type(error).__name__} status={getattr(error, 'status_code', None)}")
        raise JudgeError(sarvam_failure(error)) from error
    verdict, feedback = FEEDBACK[effect, cause]
    return Verdict(verdict=verdict, feedback=feedback)
