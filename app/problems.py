"""The design problems a learner can choose. To add one, add an entry to PROBLEMS: the page picks it up."""
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, computed_field

from .simulate import Action


class Problem(BaseModel):
    id: str
    title: str
    brief: str  # shown to the learner and given to the interviewer
    needs: list[str]  # never name a part here: it would give away the design
    actions: list[Action] = Field(min_length=1)  # what users do, and how often on an ordinary day

    @computed_field
    @property
    def normal_rps(self) -> int:
        return round(sum(a.rps for a in self.actions))


PROBLEMS = {p.id: p for p in [
    Problem(
        id="url-shortener", title="URL shortener",
        brief="Design a service that turns long web addresses into short links.",
        needs=["Create a short link from a long address",
               "Send anyone who opens a short link to the right page, fast",
               "Links are opened far more often than they are created",
               "A link must never stop working"],
        # 99 opens for each new link. An assumption for teaching, not a real company's figure.
        actions=[Action(name="Create a link", rps=5, writes=True), Action(name="Open a link", rps=495, shared=True)],
    ),
    Problem(
        id="twitter", title="Twitter app",
        brief="Design an app where people post short messages and read a feed from the people they follow.",
        needs=["Post a short message, sometimes with a photo",
               "Open a home feed with the latest posts from people you follow",
               "Feeds are read far more often than posts are written",
               "Some accounts have millions of followers"],
        # 49 feed reads for each post. Also an assumption.
        actions=[Action(name="Post a message", rps=30, writes=True), Action(name="Read the feed", rps=1470)],
    ),
]}
DEFAULT = "url-shortener"
LINES = {line for p in PROBLEMS.values() for line in (p.brief, *p.needs)}  # may be translated without a signature


def _known(problem_id: str) -> str:
    if problem_id not in PROBLEMS:
        raise ValueError("Unknown problem.")
    return problem_id


ProblemId = Annotated[str, AfterValidator(_known)]
