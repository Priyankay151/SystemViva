"""Learners are engineers: the steps use interview terms, and every term used has a definition."""
import itertools
import json
import re

import pytest
from fastapi.testclient import TestClient

from app import packs
from app import practice_design, practice_feed, practice_feed_run, practice_retry, practice_run
from app.main import GLOSSARY, app

PROBLEMS = sorted(p.parent.name for p in packs.CONTENT.glob("*/practice-run.json"))
# Everyday phrases that once stood in for a term. The right side is what to write instead.
INSTEAD = {r"busiest time|busiest traffic": "peak", r"\d a second|requests a second": "QPS", r"\d+ (of|in) every 100 (opens|people)|95 of 100": "p95",
           r"main copy|main database copy": "primary", r"read cop(y|ies)": "read replica", r"follower": "standby", r"\bclash": "collision", r"\bsymbols?\b": "characters",
           r"turn(ed|ing|s)?[ -](a |the |any )?(link |links )?off": "disable", r"web address|long address|network address": "URL or IP address",
           r"\bopens\b(?! (a|it|the|short))": "reads or redirects", r"takes? over by itself": "automatic failover", r"quick cop(y|ies)": "cache"}


def texts(value):
    if isinstance(value, dict):
        for key, inside in value.items():
            if key not in ("formula", "amount", "limit", "id", "one_handles"):
                yield from texts(inside)
    elif isinstance(value, (list, tuple)):
        for inside in value:
            yield from texts(inside)
    elif isinstance(value, str):
        yield value


def shown(problem):
    """Everything in the pack and the steps, and what our code says about small, large and unusual designs."""
    for name in ("pack", "practice", "practice-design", "practice-run", "practice-retry", "interview"):
        if (file := packs.CONTENT / problem / f"{name}.json").exists():
            yield from texts(json.loads(file.read_text()))
    built = practice_run.run_lesson(problem)
    for assumptions in ({}, *({i.id: i.high} for i in built.design.lesson.steps.inputs)):
        values = practice_design.known(built.design, assumptions, None, [0, 1, 2])
        yield from texts(practice_design.view(built.design, values))
        for counts in (None, practice_design.Counts(lb=1, app=1, cache=1, db=1, shards=2), practice_design.Counts(lb=2, app=3, cache=2, db=3, shards=9)):
            yield from texts(practice_run.view(built, practice_run.known(built, values, counts, {"saved": 1})))
            if counts:
                yield from texts(practice_design.test(built.design, values, counts).model_dump())
                if practice_retry._has_retry(problem):
                    again = practice_retry.retry_lesson(problem)
                    for choices in ({}, {"split": 0}, {"split": 2}):
                        known = practice_retry.known(again, assumptions, None, [0, 1, 2], choices)
                        yield from texts(practice_retry.view(again, known, counts))
                        for change in again.steps.changes:
                            yield from texts(practice_retry.test(again, change.id, known, counts, counts, {}))


@pytest.mark.parametrize("problem", PROBLEMS)
def test_the_steps_use_interview_terms(problem):
    wrong = {f"{text!r}: say {better}" for text in shown(problem) for phrase, better in INSTEAD.items() if re.search(phrase, text)}
    assert not wrong, "\n".join(sorted(wrong))


@pytest.mark.parametrize("problem", sorted(p.parent.name for p in packs.CONTENT.glob("*/practice.json") if p.parent.name not in PROBLEMS))
def test_unfinished_steps_use_interview_terms_too(problem):
    found = [text for file in (packs.CONTENT / problem).glob("p*.json") for text in texts(json.loads(file.read_text()))]
    people = {"follower"} if packs.load_pack(problem).shape == "feed" else set()  # in a feed app, a follower is a person
    wrong = {f"{text!r}: say {better}" for text in found for phrase, better in INSTEAD.items() if phrase not in people and re.search(phrase, text)}
    assert not wrong, "\n".join(sorted(wrong))


@pytest.mark.parametrize("problem", sorted(p.parent.name for p in packs.CONTENT.glob("*/practice-feed.json")))
def test_what_our_code_says_about_feeds_uses_interview_terms(problem):
    """Here a follower is a person, and posts or jobs a second are not requests."""
    built, found = practice_feed.feed_lesson(problem), []
    for fanout, size in itertools.product(range(3), (1, 2, 9)):
        values = practice_feed.known(built, {}, None, [0, 1, 2, 3], {"fanout": fanout})
        counts = practice_design.Counts(lb=size, app=size, queue=size, worker=size, cache=size, db=size, shards=size)
        found += [*texts(practice_feed.view(built, values)), *texts(practice_feed.test(built, values, counts).model_dump())]
    wrong = {f"{text!r}: say {better}" for text in found for phrase, better in INSTEAD.items() if phrase not in ("follower", r"\d a second|requests a second") and re.search(phrase, text)}
    assert not wrong, "\n".join(sorted(wrong))


def test_the_screens_use_interview_terms():
    for name in ("build.js", "build-design.js", "diagram.js", "terms.js", "interview-terms.js", "opening.js", "followups.js"):
        text = (packs.CONTENT.parent / "static" / name).read_text()
        for phrase in (r"busiest", r"main copy|Main copy", r"\bclash", r"a second[\"`.]"):
            assert not re.search(phrase, text), (name, phrase)


def test_every_term_is_explained_once():
    names = [n.lower() for g in GLOSSARY for n in (g["term"], *g["also"])]
    assert len(names) == len(set(names)) and all(g["means"].endswith(".") and len(g["means"]) < 160 for g in GLOSSARY)
    assert TestClient(app).get("/api/glossary").json() == GLOSSARY


@pytest.mark.parametrize("term", ["QPS", "p95", "primary", "standby", "failover", "shard key", "replication lag", "idempotency key", "collision", "hot key",
                                  "TTL", "rate limiting", "rolling deployment", "point-in-time recovery", "bottleneck", "stateless", "single point of failure"])
def test_the_terms_an_interviewer_expects_are_taught(term):
    assert term in {g["term"] for g in GLOSSARY} and any(term.lower() in t.lower() for t in shown("url-shortener"))


def test_the_terms_in_interview_mode_have_definitions():
    names = {n.lower() for g in GLOSSARY for n in (g["term"], *g["also"])}
    assert {"custom alias", "standby", "single point of failure", "primary", "qps", "302 redirect", "worker", "metric"} <= names
    assert not {"miss", "misses"} & names  # "what it misses" once showed the definition of a cache miss


@pytest.mark.parametrize("problem", sorted(p.parent.name for p in packs.CONTENT.glob("*/practice-feed-run.json")))
def test_steps_eight_to_ten_of_a_feed_use_interview_terms(problem):
    built, found = practice_feed_run.run_lesson(problem), texts(json.loads((packs.CONTENT / problem / "practice-feed-run.json").read_text()))
    found = [*found]
    for fanout, size in itertools.product(range(3), (1, 2, 9)):
        counts = practice_design.Counts(lb=size, app=size, queue=size, worker=size, cache=size, db=size, shards=size)
        found += texts(practice_feed_run.view(built, practice_feed_run.known(built, practice_feed.known(built.design, {}, None, [0, 1, 2, 3], {"fanout": fanout}), counts, {})))
    wrong = {f"{text!r}: say {better}" for text in found for phrase, better in INSTEAD.items() if phrase not in ("follower", r"\d a second|requests a second") and re.search(phrase, text)}
    assert not wrong, "\n".join(sorted(wrong))
