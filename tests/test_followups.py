"""Follow-up questions. Both Sarvam models are replaced by stand-ins, so these tests spend no credits."""
import json
from types import SimpleNamespace

import pytest
import sarvamai
from fastapi.testclient import TestClient

from app import followups, interview, packs
from app.followups import Said, safe_lead
from app.main import app

client = TestClient(app)
BUILT = interview.interview("url-shortener")
IDS = [p.id for p in BUILT.points]
DESIGN = {"text": "Clients reach an app server. It looks up the short code in the database."}


@pytest.fixture(autouse=True)
def owner_approved(monkeypatch):
    """The questions may be waiting for approval while they are being changed."""
    monkeypatch.setattr(interview, "approved", lambda built: built.id == "url-shortener")


@pytest.fixture
def sarvam(monkeypatch):
    """`yes` holds the ids of the things that Prism hears. `reply` is what Sarvam 105B sends."""
    fake = SimpleNamespace(yes=set(), quote="w1", reply={"point": "", "lead_in": ""}, asked=[], wrote=[], error=None, write_error=None)

    def decide(**kwargs):
        fake.asked.append(kwargs)
        if fake.error:
            raise fake.error
        sure = fake.yes if isinstance(fake.yes, dict) else dict.fromkeys(fake.yes, 0.9)
        return SimpleNamespace(answers={k: SimpleNamespace(noul=sure.get(k, 0.1), choice=fake.quote) for k in kwargs["questions"]})

    def write(**kwargs):
        fake.wrote.append(kwargs)
        if fake.write_error:
            raise fake.write_error
        content = fake.reply if isinstance(fake.reply, str) else json.dumps(fake.reply)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])

    monkeypatch.setenv("SARVAM_API_KEY", "test-key")
    monkeypatch.setattr(sarvamai, "SarvamAI", lambda **_: SimpleNamespace(
        decisions=SimpleNamespace(create=decide), chat=SimpleNamespace(completions_v2=write, completions=SimpleNamespace(completions_v2=write))))
    return fake


def ask(**body):
    response = client.post("/api/follow-up", json={"problem": "url-shortener", "level": "experienced", "said": [DESIGN], **body})
    assert response.status_code == 200, response.text
    return response.json()


def everything(point):
    p = next(p for p in BUILT.points if p.id == point)
    return {f"{point}_{n}" for n in range(len(p.needs))}


def test_the_most_critical_gap_comes_first(sarvam):
    first = ask()["next"]
    assert first["id"] == "redirect-flow" and first["number"] == 1
    sarvam.yes = everything("redirect-flow")
    assert ask()["next"]["id"] == "unique-codes"  # already covered, so it isn't asked


def test_the_model_may_only_choose_among_the_most_critical_gaps(sarvam):
    sarvam.reply = {"point": "durability", "lead_in": ""}
    assert ask()["next"]["id"] == "durability"
    offered = json.loads(sarvam.wrote[0]["messages"][1]["content"])["questions"]
    assert list(offered) == IDS[:3]
    for reply in ({"point": "monitoring", "lead_in": ""}, {"point": "made-up", "lead_in": ""}, "not json"):
        sarvam.reply = reply
        assert ask()["next"]["id"] == "redirect-flow"


def test_nice_to_have_points_wait_for_the_must_cover_ones(sarvam):
    must = [p.id for p in BUILT.points if p.priority == "must"]
    assert [p.id for p in followups.shortlist(BUILT, "experienced", must[:4], [])] == [must[4]]
    assert followups.shortlist(BUILT, "experienced", [], must)[0].priority == "should"


def test_the_approved_question_is_never_rewritten(sarvam):
    sarvam.reply = {"point": "redirect-flow", "lead_in": "You start with an app server and a database."}
    question = ask()["next"]["question"]
    assert question == "You start with an app server and a database. Walk me through what happens when someone opens a short URL."


@pytest.mark.parametrize("lead", [
    "You have a cache in front.",  # they never said it, so it would give an answer away
    "Good, you have a database.", "You missed the database.", "You use a database, right?", "Your database handles 5,000 QPS.",
    "Clients reach an app server.",  # only repeats their own sentence
    "See https://example.com for the database.", "<b>database</b>", "database " * 20, ""])
def test_a_lead_in_that_judges_or_gives_something_away_is_dropped(lead):
    assert safe_lead(lead, [Said(text=DESIGN["text"])], "Walk me through it.") == ""


def test_covered_needs_everything_and_a_real_sentence(sarvam):
    point, last = "redirect-flow", [DESIGN, {"text": "It sends a 302.", "about": "redirect-flow"}]
    for yes, quote, status in ((everything(point), "w3", "covered"), (everything(point), "none", "vague"), (everything(point), "w99", "vague"),
                               ({f"{point}_0"}, "w3", "vague"), (set(), "w3", "missed")):
        sarvam.yes, sarvam.quote = yes, quote
        mark = ask(said=last, asked=[point])["marks"][0]
        assert (mark["id"], mark["status"]) == (point, status)
        assert mark["quote"] in ("", "It sends a 302.") and bool(mark["quote"]) == (quote == "w3" and bool(yes))


def test_nothing_is_given_away_before_a_point_is_asked(sarvam):
    marks = ask(asked=["redirect-flow"])["marks"]
    assert marks[0]["needs"] and all(not m["needs"] and not m["quote"] for m in marks[1:])


def test_prism_sees_which_question_was_answered(sarvam):
    ask(said=[DESIGN, {"text": "Yes, 99.9%.", "about": "availability"}], asked=["availability"])
    heard = sarvam.asked[0]["state"]["learner_words"]
    assert heard[-1]["when"].startswith("answering: What availability target") and heard[-1]["text"] == "Yes, 99.9%."
    assert sarvam.asked[0]["model"] == "sarvam-prism"


def test_beginners_are_checked_only_on_what_they_were_taught(sarvam):
    ask(level="beginner")
    questions = sarvam.asked[0]["questions"]
    assert "unique-codes_0" in questions and "unique-codes_1" not in questions


def test_the_interview_ends(sarvam):
    assert ask(asked=IDS[:interview.ROUNDS])["next"] is None
    assert ask(covered=IDS)["next"] is None


def test_i_already_covered_this(sarvam):
    sarvam.yes = {k: 0.4 for k in everything("unique-codes")}  # not enough at first, enough on a second look
    assert next(m for m in ask()["marks"] if m["id"] == "unique-codes")["status"] == "missed"
    again = ask(disputed="unique-codes")
    assert again["marks"][0]["status"] == "covered" and again["next"]["id"] != "unique-codes"
    sarvam.yes = set()
    again = ask(disputed="unique-codes")
    assert again["next"] is None and again["marks"][0]["needs"] == []  # still open, and no answer is given away


@pytest.mark.parametrize("broken", ["prism", "writer", "limit", "offline"])
def test_the_interview_carries_on_when_a_model_cannot_help(sarvam, monkeypatch, broken):
    if broken == "prism":
        sarvam.error = RuntimeError("down")
    if broken == "writer":
        sarvam.write_error = RuntimeError("down")
    if broken == "limit":
        monkeypatch.setenv("DAILY_CREDITS", "0")
    if broken == "offline":
        monkeypatch.delenv("SARVAM_API_KEY")
    data = ask(said=[DESIGN, {"text": "A 302.", "about": "redirect-flow"}], asked=["redirect-flow"])
    assert data["next"]["id"] == "unique-codes" and data["marks"][0]["id"] == "redirect-flow" and data["marks"][0]["needs"]
    assert data["marks"][0]["status"] == ("missed" if broken == "writer" else "unchecked")
    assert bool(data["notice"]) == (broken in ("prism", "limit"))


def test_bad_requests_never_reach_a_model(sarvam):
    for change in ({"said": []}, {"said": [{"text": "x" * 1001}]}, {"asked": ["made-up"]}, {"disputed": "made-up"}, {"asked": IDS[:7]}, {"level": "expert"}):
        assert client.post("/api/follow-up", json={"said": [DESIGN], "level": "experienced"} | change).status_code == 422, change
    assert client.post("/api/follow-up", json={"said": [DESIGN], "problem": "twitter"}).status_code == 404
    assert not sarvam.asked and not sarvam.wrote


def test_credits_are_counted(sarvam, fresh_limits):
    ask()
    questions = len(sarvam.asked[0]["questions"])
    assert fresh_limits.spent == pytest.approx(0.01 * questions + 0.1) and fresh_limits.spent < 0.5


def test_only_approved_questions_are_offered(monkeypatch):
    offered = lambda: {p["id"]: p["followups"] for p in client.get("/api/problems").json()}
    monkeypatch.delenv("GUIDE_PREVIEW", raising=False)
    assert offered() == {"url-shortener": True, "twitter": False}
    monkeypatch.setattr(interview, "approved", lambda _: False)
    assert offered()["url-shortener"] is False


def test_every_question_fits_in_one_spoken_line():
    known = interview.values(BUILT)
    assert all(len(interview.words(p, known)["ask"]) + followups.MAX_LEAD < followups.MAX_SPOKEN for p in BUILT.points)


def test_the_sample_answers_cover_every_must_cover_point():
    samples = json.loads((packs.CONTENT.parent / "tests" / "samples" / "url-shortener.json").read_text())
    must = {p.id for p in BUILT.points if p.priority == "must"}
    assert {(s["point"], s["expect"]) for s in samples} == {(p, e) for p in must for e in ("covered", "vague", "missed")}


def test_clarifying_questions_get_our_approved_answers(sarvam, monkeypatch):
    sarvam.yes = {"q0", "q4"}
    data = client.post("/api/clarify", json={"text": "How much traffic? Must it work at once?"}).json()
    assert [a["answer"] for a in data["answers"]] == ["1 million new URLs and 100 million redirects.", "Yes."]
    sarvam.error = RuntimeError("down")
    data = client.post("/api/clarify", json={"text": "How much traffic?"}).json()
    assert data["answers"] == [] and "from the list" in data["notice"]
    monkeypatch.delenv("SARVAM_API_KEY")
    assert "from the list" in client.post("/api/clarify", json={"text": "How much traffic?"}).json()["notice"]


def test_the_opening_is_served_only_when_approved(monkeypatch):
    data = client.get("/api/interview/url-shortener").json()
    assert [o["id"] for o in data["opening"]] == ["clarify", "estimate", "design", "size"] and all(o["signature"] for o in data["opening"])
    assert client.get("/api/interview/twitter").status_code == 404 and client.post("/api/clarify", json={"problem": "twitter", "text": "x"}).status_code == 404
    monkeypatch.delenv("GUIDE_PREVIEW", raising=False)
    monkeypatch.setattr(interview, "approved", lambda _: False)
    assert client.get("/api/interview/url-shortener").status_code == 404


WALK = "Walk me through what happens when someone opens a short URL."


@pytest.mark.parametrize("lead", [
    f"You said yes to the design. {WALK}",  # what the owner saw: the question came twice
    WALK, "Now tell me what happens when someone opens a short URL.", "Let's see what happens when a short URL opens.", "You said yes to the design.",
    "How does each URL get its own short code, then."])  # another question from the list
def test_the_question_is_never_asked_twice(lead, sarvam):
    others = [interview.words(p, interview.values(BUILT))["ask"] for p in BUILT.points]
    said = [Said(text=DESIGN["text"]), Said(text="yes")]
    assert safe_lead(lead, said, WALK, others) == ""
    sarvam.reply = {"point": "redirect-flow", "lead_in": lead}
    assert ask(said=[DESIGN, {"text": "yes"}])["next"]["question"].count("Walk me through") == 1


def test_a_useful_lead_in_still_works():
    assert safe_lead("You look up the short code in the database.", [Said(text=DESIGN["text"])], WALK) != ""
