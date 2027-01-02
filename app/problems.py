"""The design problems a learner can choose. To add one, add an entry to PROBLEMS: the page picks it up."""
import os
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, computed_field

from .simulate import Action


class Problem(BaseModel):
    id: str
    title: str
    brief: str  # shown to the learner and given to the interviewer
    drawing: str = Field(default="", exclude=True)  # for the model only: how to draw parts that other problems don't have
    steps: int = 0  # how many of the ten guided steps are ready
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
        brief="Design an app where people publish short posts and read a home feed from the accounts they follow.",
        needs=["Create a short post, sometimes with a photo",
               "Follow other accounts",
               "Load a home feed with the newest posts from the accounts you follow",
               "Delete your own post",
               "Feeds are loaded far more often than posts are created",
               "Some accounts have millions of followers"],
        # Peak QPS, worked out in content/twitter/pack.json. A test keeps the two in step.
        actions=[Action(name="Create a post", rps=174, writes=True, reaches=200), Action(name="Load the home feed", rps=3472, builds=20)],
    ),
]}
# Being written. Only the private preview (GUIDE_PREVIEW=1) shows these, until the owner approves them and they move to PROBLEMS.
DRAFTS = {p.id: p for p in [
    Problem(
        id="notification-service", title="Notification service",
        brief="Design a service that other teams use to send push notifications, SMS and email to users, through outside providers.",
        drawing="Each outside provider that the candidate mentions, such as an SMS provider, an email provider, a push provider or Twilio, is a separate part of type service. "
                "Add every one they mention, and connect whatever calls it to it.",
        needs=["Send an urgent notification, such as a login code, to one user",
               "Send a campaign to millions of users",
               "Let users choose which notifications they get",
               "Show the status of a notification",
               "Outside providers are slow, and sometimes fail"],
        # Peak rates, worked out in content/notification-service/pack.json. A test keeps the two in step.
        actions=[Action(name="Send an urgent notification", rps=1042, writes=True, channels={"push": 0.75, "sms": 0.05, "email": 0.2}),
                 Action(name="Send a campaign", rps=8333, writes=True, bulk=True, channels={"push": 1})],
    ),
]}
ALL = PROBLEMS | DRAFTS
DEFAULT = "url-shortener"
LINES = {line for p in ALL.values() for line in (p.brief, *p.needs)}  # may be translated without a signature


def listed() -> dict[str, Problem]:
    return ALL if os.environ.get("GUIDE_PREVIEW") == "1" else PROBLEMS


def _known(problem_id: str) -> str:
    if problem_id not in listed():
        raise ValueError("Unknown problem.")
    return problem_id


ProblemId = Annotated[str, AfterValidator(_known)]
