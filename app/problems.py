"""The design problems a learner can choose. To add one, add an entry to PROBLEMS: the page picks it up."""
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, computed_field

from .simulate import Action


class Problem(BaseModel):
    id: str
    title: str
    brief: str  # shown to the learner and given to the interviewer
    guided: bool = False  # true once the owner has approved its steps; see practice.py
    followups: bool = False  # true once the owner has approved its interview questions; see interview.py
    needs: list[str]  # never name a component here: it would give away the design
    actions: list[Action] = Field(min_length=1)  # what users do, and how often at the busiest time of a normal day

    @computed_field
    @property
    def normal_rps(self) -> int:
        return round(sum(a.rps for a in self.actions))


PROBLEMS = {p.id: p for p in [
    Problem(
        id="url-shortener", title="URL shortener",
        brief="Design a service that turns long URLs into short ones.",
        needs=["Create a short URL from a long one",
               "Redirect anyone who opens a short URL to the right page, fast",
               "Short URLs are opened far more often than they are created",
               "A saved URL must never be lost"],
        # The busiest time, worked out in content/url-shortener/pack.json. A test keeps the two in step.
        actions=[Action(name="Create a short URL", rps=35, writes=True), Action(name="Redirect a short URL", rps=3472, shared=True)],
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
