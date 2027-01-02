import json
import secrets
from pathlib import Path
from typing import Annotated, Literal

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import followups, practice, practice_design, practice_feed, practice_feed_run, practice_retry, practice_run, scorecard
from .attacks import HOLDS, Attack, next_attack
from .graph import Graph, apply_ops, say_back
from .guide import available, page_view
from . import interview as questions
from .interpreter import InterpreterError, interpret, mode, offline
from .languages import NAMES, Language, TranslationError, is_translated, translate
from .judge import JudgeError, Verdict, judge
from .lessons import lesson_for
from .limits import PER_CHECK, PER_DESIGN, PER_LISTEN, PER_PHOTO, PER_SCORECARD, LimitReached, limits
from .notes import MAX_PHOTO_BYTES, NotesError, check_photo, read_notes
from .problems import ALL, DEFAULT, LINES, Problem, ProblemId, listed
from .simulate import SimResult, simulate
from .speech import (MAX_AUDIO_BYTES, MAX_SECONDS, MAX_SPOKEN, SpeechError, check_line, check_recording,
                     is_free, language_of, shorten, sign, speak, transcribe)

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
TEMPLATE = json.loads((ROOT / "content" / "template.json").read_text())
GLOSSARY = json.loads((ROOT / "content" / "glossary.json").read_text())
app = FastAPI(title="SystemViva")


class SayRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    graph: Graph = Field(default_factory=Graph)
    problem: ProblemId = DEFAULT
    language: Language = "en-IN"


class SayResponse(BaseModel):
    graph: Graph
    reply: str
    signature: str  # lets the browser ask /api/speak to say this reply
    notice: str = ""  # set when a limit was reached and the offline parser was used instead
    skipped: list[str]
    heard: str = ""  # says back the design, for the learner to confirm
    heard_signature: str = ""


class SpeakRequest(BaseModel):
    text: str = Field(min_length=1, max_length=MAX_SPOKEN)
    signature: str = Field(max_length=64)
    language: Language = "en-IN"


class TranslateRequest(SpeakRequest):
    signature: str = Field(default="", max_length=64)  # not needed for the fixed problem text


class TranslateResponse(BaseModel):
    text: str
    signature: str  # lets the browser ask /api/speak to say the translation


class JudgeResponse(Verdict):
    signature: str


class AttackRequest(BaseModel):
    graph: Graph
    problem: ProblemId = DEFAULT
    traffic: float = Field(default=1, ge=1, le=100)
    killed: list[str] = Field(default_factory=list, max_length=30)


class JudgeRequest(AttackRequest):
    answer: str = Field(min_length=1, max_length=1000)


class ScoreRequest(BaseModel):
    problem: ProblemId = DEFAULT
    graph: Graph
    said: list[Annotated[str, Field(max_length=1000)]] = Field(default_factory=list, max_length=10)
    rounds: list[scorecard.Round] = Field(min_length=1, max_length=10)


class ScoreResponse(scorecard.Scorecard):
    signature: str  # lets the browser ask /api/speak to say the tip


class AttackResponse(SimResult):
    held: bool  # the design survived
    lesson: str  # "" if there is nothing to teach
    signature: str  # lets the browser ask /api/speak to say the lesson


class NextAttackRequest(BaseModel):
    graph: Graph
    problem: ProblemId = DEFAULT
    used: list[str] = Field(default_factory=list, max_length=200)  # ids of attacks already faced


class NextAttackResponse(BaseModel):
    attack: Attack | None  # None when every attack that hurts has been faced
    signature: str = ""  # lets the browser ask /api/speak to say the question


@app.middleware("http")
async def always_check_for_updates(request: Request, call_next):
    """Without this, browsers may keep running an old app.js after an update."""
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-cache"
    return response


@app.middleware("http")
async def know_the_session(request: Request, call_next):
    """A random id, used only to count usage. Clearing it doesn't get around the daily cap."""
    known = request.cookies.get("session", "")
    request.state.session = known if 0 < len(known) <= 64 else secrets.token_urlsafe(16)
    response = await call_next(request)
    if request.state.session != known:
        secure = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
        response.set_cookie("session", request.state.session, httponly=True, samesite="lax", secure=secure)
    return response


@app.exception_handler(LimitReached)
def limit_reached(request: Request, error: LimitReached) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, 429)


@app.get("/api/status")
def status() -> dict:
    return {"mode": mode(), "languages": [
        {"id": i, "name": own if own == name else f"{own} ({name})"} for i, (name, own) in NAMES.items()]}


def steps_ready(problem_id: str) -> int:
    if practice_run.ready(problem_id) or practice_feed_run.ready(problem_id):
        return 10
    if practice_design.ready(problem_id):
        return 7 if practice_feed.ready(problem_id) or practice_design.design_lesson(problem_id).steps.parts else 5
    return 3 if practice.ready(problem_id) else 0


@app.get("/api/problems")
def problems() -> list[Problem]:
    return [p.model_copy(update={"guided": practice.ready(p.id), "steps": steps_ready(p.id), "followups": followups.ready(p.id)}) for p in listed().values()]


def in_language(reply: str, language: Language, session: str) -> str:
    """The model sometimes answers in English when asked not to, so translate the reply if it did."""
    if not reply or language == "en-IN" or language_of(reply) != "en-IN":
        return reply
    try:
        if mode() == "sarvam" and not is_translated(reply, language):
            limits.spend(session, translated=len(reply))
        return translate(reply, language)
    except (LimitReached, TranslationError):
        return reply  # English is better than nothing


@app.post("/api/say")
def say(request: SayRequest, http: Request) -> SayResponse:
    notice = ""
    try:
        if mode() == "sarvam":
            limits.spend(http.state.session, turns=1, credits=PER_DESIGN)
        result = interpret(request.text, request.graph, f"{ALL[request.problem].brief} {ALL[request.problem].drawing}".strip(),
                           NAMES[request.language][0])
    except LimitReached as error:
        result = offline(request.text, request.graph)
        notice = f"{error} You can keep going in basic mode, which understands simple sentences that name the parts."
    except InterpreterError as error:
        raise HTTPException(502, str(error)) from error
    graph, skipped = apply_ops(request.graph, result.ops)
    reply = shorten(in_language(shorten(result.reply), request.language, http.state.session))
    heard = say_back(request.graph, graph)
    return SayResponse(graph=graph, reply=reply, signature=sign(reply), notice=notice, skipped=skipped,
                       heard=heard, heard_signature=sign(heard))


async def read_body(request: Request, most: int) -> bytes:
    """The raw file, so no form-parsing dependency is needed. Stops just past the limit; the checks then refuse it."""
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > most:
            break
    return bytes(body)


@app.post("/api/read-notes")
async def read_photo(request: Request, language: Language = "en-IN") -> dict:
    photo = await read_body(request, MAX_PHOTO_BYTES)
    try:
        check_photo(photo)
        limits.spend(request.state.session, photos=1, credits=PER_PHOTO)
        return {"text": await run_in_threadpool(read_notes, photo, language)}
    except NotesError as error:
        raise HTTPException(error.status, str(error)) from error


@app.post("/api/transcribe")
async def transcribe_audio(request: Request, language: Language = "en-IN") -> dict:
    audio = await read_body(request, MAX_AUDIO_BYTES)
    kind, session = request.headers.get("content-type", ""), request.state.session
    try:
        check_recording(audio, kind)
        limits.spend(session, audio=MAX_SECONDS)
        text, seconds = await run_in_threadpool(transcribe, audio, kind, language)
        limits.give_back_audio(session, MAX_SECONDS - seconds)
    except SpeechError as error:
        raise HTTPException(error.status, str(error)) from error
    return {"text": text}


@app.post("/api/speak")
def speak_reply(request: SpeakRequest, http: Request) -> Response:
    try:
        check_line(request.text, request.signature)
        if not is_free(request.text, request.language):
            limits.spend(http.state.session, chars=len(request.text))
        return Response(speak(request.text, request.signature, request.language), media_type="audio/mpeg")
    except SpeechError as error:
        raise HTTPException(error.status, str(error)) from error


@app.post("/api/translate")
def translate_line(request: TranslateRequest, http: Request) -> TranslateResponse:
    """Translates only lines this server wrote, for the same reason /api/speak checks signatures."""
    try:
        if request.text not in LINES and request.text not in scorecard.LINES:
            check_line(request.text, request.signature)
        if mode() == "sarvam" and not is_translated(request.text, request.language):
            limits.spend(http.state.session, translated=len(request.text))
        text = shorten(translate(request.text, request.language))
    except (SpeechError, TranslationError) as error:
        raise HTTPException(error.status, str(error)) from error
    return TranslateResponse(text=text, signature=sign(text))


def run(request: AttackRequest) -> SimResult:
    try:
        return simulate(request.graph, ALL[request.problem].actions, request.traffic, request.killed)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@app.post("/api/judge")
def judge_answer(request: JudgeRequest, http: Request) -> JudgeResponse:
    """Runs the simulator again, so the facts never come from the browser."""
    result = run(request)
    if mode() == "sarvam":
        limits.spend(http.state.session, turns=1, credits=PER_CHECK)
    try:
        verdict = judge(request.answer, request.graph, result, request.traffic, request.killed)
    except JudgeError as error:
        raise HTTPException(error.status, str(error)) from error
    return JudgeResponse(**verdict.model_dump(), signature=sign(verdict.feedback))


@app.post("/api/score")
def score_session(request: ScoreRequest, http: Request) -> ScoreResponse:
    """Every success rate is worked out again here, so the facts never come from the browser."""
    if mode() == "sarvam":
        limits.spend(http.state.session, scorecards=1, credits=PER_SCORECARD)
    try:
        card = scorecard.score(ALL[request.problem], request.graph, request.said, request.rounds)
    except JudgeError as error:
        raise HTTPException(error.status, str(error)) from error
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return ScoreResponse(**card.model_dump(), signature=sign(card.tip))


@app.post("/api/attack")
def attack(request: AttackRequest) -> AttackResponse:
    result = run(request)
    lesson = lesson_for(request.graph, result, request.killed)
    return AttackResponse(**result.model_dump(), held=result.success_rate >= HOLDS, lesson=lesson,
                          signature=sign(lesson))


@app.post("/api/next-attack")
def choose_attack(request: NextAttackRequest) -> NextAttackResponse:
    """Sends the question but not the result, so the learner has to answer first."""
    if not request.graph.nodes:
        raise HTTPException(422, "Describe your design first, then I'll attack it.")
    try:
        ranked = flows = None
        if followups.ready(request.problem):
            built = questions.interview(request.problem)
            ranked, flows = questions.attacks_for(built, request.graph), [f.action for f in built.flows]
        attack = next_attack(request.graph, ALL[request.problem].actions, request.used, ranked, flows)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return NextAttackResponse(attack=attack, signature=sign(attack.question) if attack else "")


class FollowUpRequest(BaseModel):
    """Everything said so far. The browser keeps the session, so nothing the learner says is stored here."""
    problem: ProblemId = DEFAULT
    level: Literal["beginner", "experienced"] = "beginner"
    said: list[followups.Said] = Field(min_length=1, max_length=20)
    asked: list[Annotated[str, Field(max_length=40)]] = Field(default_factory=list, max_length=questions.ROUNDS)  # oldest first
    covered: list[Annotated[str, Field(max_length=40)]] = Field(default_factory=list, max_length=40)
    disputed: str | None = Field(default=None, max_length=40)  # "I already covered this"


class ClarifyRequest(BaseModel):
    problem: ProblemId = DEFAULT
    text: str = Field(min_length=1, max_length=1000)


def questions_for(problem_id: str) -> questions.Interview:
    if not followups.ready(problem_id):
        raise HTTPException(404, "This problem has no interview questions yet.")
    return questions.interview(problem_id)


@app.get("/api/interview/{problem_id}")
def interview_opening(problem_id: str) -> dict:
    """What the interviewer asks first, and the questions that learners can ask back."""
    built = questions_for(problem_id)
    return {"opening": [o | {"signature": sign(o["ask"])} for o in questions.prompts(built)], "clarify": questions.clarifying(built)}


@app.get("/api/interview/{problem_id}/points")
def interview_points(problem_id: str, level: Literal["beginner", "experienced"] = "beginner") -> list[dict]:
    """What a complete interview covers, for the scorecard. The browser asks only at the end."""
    return questions.report(questions_for(problem_id), level)


@app.post("/api/clarify")
def clarify(request: ClarifyRequest, http: Request) -> dict:
    """Finds which approved questions the learner asked, and gives our approved answers."""
    listed = questions.clarifying(questions_for(request.problem))
    if mode() != "sarvam":
        return {"answers": [], "notice": "Without a Sarvam key, choose your questions from the list."}
    try:
        limits.spend(http.state.session, turns=1, credits=PER_LISTEN * len(listed))
        return {"answers": followups.answer(listed, request.text), "notice": ""}
    except (LimitReached, JudgeError) as error:
        return {"answers": [], "notice": f"I couldn't read that. Choose your questions from the list. {error}"}


class FollowUp(BaseModel):
    id: str
    name: str
    number: int
    question: str
    signature: str  # lets the browser ask /api/speak to say this question
    hint: str
    bigger_hint: str
    answer: str


class FollowUpResponse(BaseModel):
    marks: list[followups.Mark]  # what a good answer needs is listed only for a point that was already asked
    next: FollowUp | None  # None when the questions are finished, or a disputed point is still open
    rounds: int = questions.ROUNDS
    notice: str = ""


@app.post("/api/follow-up")
def follow_up(request: FollowUpRequest, http: Request) -> FollowUpResponse:
    """Marks what the learner said, then asks about the most critical gap. Any model failure falls back to our own order."""
    built, session, notice = questions_for(request.problem), http.state.session, ""
    level, online = request.level, mode() == "sarvam"
    known, points = questions.values(built), {p.id: p for p in questions.points_for(built, level)}
    if {*request.asked, *([request.disputed] if request.disputed else [])} - points.keys():
        raise HTTPException(422, "Unknown question.")
    checking = followups.to_check(built, level, request.asked, request.covered, request.disputed)
    last = request.asked[-1] if request.asked else None
    marks: list[followups.Mark] = []
    try:
        if online and checking:
            limits.spend(session, turns=1, credits=PER_LISTEN * sum(len(p.needs) + 1 for p in checking))
            marks = followups.listen(built, level, checking, request.said, followups.YES_AGAIN if request.disputed else followups.YES)
    except (LimitReached, JudgeError) as error:
        notice = f"Your answer couldn't be checked, so compare it with ours. {error}"
    if request.disputed:
        if not marks:
            raise HTTPException(503, notice or "Checking answers needs a Sarvam key.")
        if marks[0].status != "covered":
            return FollowUpResponse(marks=[followups.Mark(id=marks[0].id, name=marks[0].name, status=marks[0].status)], next=None)
    elif not marks and last:
        needs = [followups.Heard(text=n["text"], said=False) for n in questions.words(points[last], known)["needs"]]
        marks = [followups.Mark(id=last, name=points[last].name, status="unchecked", needs=needs)]
    covered = {*request.covered, *(m.id for m in marks if m.status == "covered")}
    gaps, lead = followups.shortlist(built, level, request.asked, list(covered)), ""
    chosen = gaps[0] if gaps else None
    if chosen and online and not notice:
        try:
            limits.spend(session, credits=PER_DESIGN)
            chosen, lead = followups.choose(gaps, request.said, known)
        except (LimitReached, InterpreterError):
            pass  # the approved question works without a lead-in
    told = {*request.asked, request.disputed}
    shown = [m if m.id in told else m.model_copy(update={"needs": [], "quote": ""}) for m in marks]
    if not chosen:
        return FollowUpResponse(marks=shown, next=None, notice=notice)
    text, w = followups.line(chosen, lead, known), questions.words(chosen, known)
    return FollowUpResponse(marks=shown, notice=notice, next=FollowUp(
        id=chosen.id, name=chosen.name, number=len(request.asked) + 1, question=text, signature=sign(text),
        hint=w["hint"], bigger_hint=w["bigger_hint"], answer=w["answer"]))


@app.get("/api/guide")
def guide_pages() -> list[dict]:
    return available()


@app.get("/api/guide/{page_id}")
def guide_page(page_id: str) -> dict:
    view = page_view(page_id)
    if view is None:
        raise HTTPException(404, "There is no page with that name.")
    return view


@app.get("/guide/{page_id}")
def guide(page_id: str) -> FileResponse:
    return FileResponse(ROOT / "static" / "guide.html")


class NumbersRequest(BaseModel):
    assumptions: dict[str, float] = Field(max_length=10)


def steps_for(problem_id: str) -> practice.Lesson:
    if not practice.ready(problem_id):
        raise HTTPException(404, "This problem can't be built step by step yet.")
    return practice.lesson(problem_id)


@app.get("/api/practice/{problem_id}")
def practice_steps(problem_id: str) -> dict:
    return practice.view(steps_for(problem_id)) | {
        "design": practice_design.ready(problem_id), "run": practice_run.ready(problem_id) or practice_feed_run.ready(problem_id),
        "retry": practice_retry.ready(problem_id)}


@app.post("/api/practice/{problem_id}/numbers")
def practice_numbers(problem_id: str, request: NumbersRequest) -> dict:
    """The estimation sheet, worked out from the learner's own assumptions."""
    lesson = steps_for(problem_id)
    try:
        return practice.sheet(lesson, request.assumptions)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error





class DesignRequest(NumbersRequest):
    """What the learner decided in the first three steps."""
    target: float | None = None
    kept: list[int] = Field(max_length=20)
    choices: dict[str, int] = Field(default_factory=dict, max_length=40)  # the earlier choices that these steps follow


class TestRequest(DesignRequest):
    counts: practice_design.Counts


def design_for(problem_id: str) -> practice_design.DesignLesson:
    if not practice_design.ready(problem_id):
        raise HTTPException(404, "This part isn't ready yet.")
    return practice_design.design_lesson(problem_id)


def feed_for(problem_id: str, request: DesignRequest) -> tuple[practice_feed.FeedLesson, dict[str, float]]:
    built = practice_feed.feed_lesson(problem_id)
    return built, practice_feed.known(built, request.assumptions, request.target, request.kept, request.choices)


@app.post("/api/practice/{problem_id}/design")
def practice_design_steps(problem_id: str, request: DesignRequest) -> dict:
    built = design_for(problem_id)
    try:
        shown = practice_design.view(built, practice_design.known(built, request.assumptions, request.target, request.kept))
        return shown | practice_feed.view(*feed_for(problem_id, request)) if practice_feed.ready(problem_id) else shown
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@app.post("/api/practice/{problem_id}/design/test")
def practice_design_test(problem_id: str, request: TestRequest) -> practice_design.Tested:
    """Runs the learner's own design with the learner's own numbers. No model is involved."""
    built = design_for(problem_id)
    try:
        if practice_feed.ready(problem_id):
            return practice_feed.test(*feed_for(problem_id, request), request.counts)
        values = practice_design.known(built, request.assumptions, request.target, request.kept)
        return practice_design.test(built, values | practice_design.shard_key(built, request.choices), request.counts)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


class RunRequest(DesignRequest):
    counts: practice_design.Counts | None = None


@app.post("/api/practice/{problem_id}/run")
def practice_run_steps(problem_id: str, request: RunRequest) -> dict:
    feed = practice_feed_run.ready(problem_id)
    if not feed and not practice_run.ready(problem_id):
        raise HTTPException(404, "This part isn't ready yet.")
    try:
        if feed:
            built = practice_feed_run.run_lesson(problem_id)
            return practice_feed_run.view(built, practice_feed_run.known(built, feed_for(problem_id, request)[1], request.counts, request.choices))
        built = practice_run.run_lesson(problem_id)
        values = practice_design.known(built.design, request.assumptions, request.target, request.kept)
        return practice_run.view(built, practice_run.known(built, values, request.counts, request.choices))
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


class RetryRequest(TestRequest):
    """`counts` is the design they finished with. The rest is what they did after the change."""
    change: str = Field(default="", max_length=40)
    later: practice_design.Counts | None = None
    guesses: dict[practice_retry.Part, Literal["more", "same"]] = Field(default_factory=dict)


@app.post("/api/practice/{problem_id}/retry")
def practice_retry_steps(problem_id: str, request: RetryRequest) -> dict:
    """One requirement changes. Without `later`, this is what they see before they predict."""
    if not practice_retry.ready(problem_id):
        raise HTTPException(404, "There is no changed version of this problem yet.")
    built = practice_retry.retry_lesson(problem_id)
    try:
        values = practice_retry.known(built, request.assumptions, request.target, request.kept, request.choices)
        if request.later is None:
            return practice_retry.view(built, values, request.counts)
        return practice_retry.test(built, request.change, values, request.counts, request.later, request.guesses)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@app.get("/api/practice/{problem_id}/diagram")
def complete_diagram(problem_id: str) -> dict:
    """Our own complete design, for comparing with at the end."""
    if practice_feed_run.ready(problem_id):
        return practice_feed_run.diagram(practice_feed_run.ours(practice_feed_run.run_lesson(problem_id)))
    if not practice_run.ready(problem_id):
        raise HTTPException(404, "There is no complete design for this problem yet.")
    return practice_run.diagram(practice_run.ours(practice_run.run_lesson(problem_id)))


@app.get("/build")
def build() -> FileResponse:
    return FileResponse(ROOT / "static" / "build.html")


@app.get("/api/glossary")
def glossary() -> list[dict]:
    """Interview terms and what they mean, used by every problem."""
    return GLOSSARY


@app.get("/api/template")
def template() -> list[dict]:
    """The steps every problem follows, and how deep each level goes."""
    return TEMPLATE


@app.get("/")
def home() -> FileResponse:
    return FileResponse(ROOT / "static" / "welcome.html")


@app.get("/interview")
def interview() -> FileResponse:
    return FileResponse(ROOT / "static" / "interview.html")


app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
