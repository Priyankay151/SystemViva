"""The design problems a learner can choose. To add one, add an entry to PROBLEMS: the page picks it up."""
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field


class Problem(BaseModel):
    id: str
    title: str
    brief: str  # shown to the learner and given to the interviewer
    needs: list[str]  # never name a part here: it would give away the design
    normal_rps: int = Field(gt=0)  # requests per second on an ordinary day


PROBLEMS = {p.id: p for p in [
    Problem(
        id="url-shortener", title="URL shortener", normal_rps=500,
        brief="Design a service that turns long web addresses into short links.",
        needs=["Create a short link from a long address",
               "Send anyone who opens a short link to the right page, fast",
               "Links are opened far more often than they are created",
               "A link must never stop working"],
    ),
    Problem(
        id="twitter", title="Twitter app", normal_rps=1500,
        brief="Design an app where people post short messages and read a feed from the people they follow.",
        needs=["Post a short message, sometimes with a photo",
               "Open a home feed with the latest posts from people you follow",
               "Feeds are read far more often than posts are written",
               "Some accounts have millions of followers"],
    ),
]}
DEFAULT = "url-shortener"
LINES = {line for p in PROBLEMS.values() for line in (p.brief, *p.needs)}  # may be translated without a signature


def _known(problem_id: str) -> str:
    if problem_id not in PROBLEMS:
        raise ValueError("Unknown problem.")
    return problem_id


ProblemId = Annotated[str, AfterValidator(_known)]
