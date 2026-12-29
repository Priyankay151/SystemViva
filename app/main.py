import json
import secrets
from pathlib import Path
from typing import Annotated

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import practice, practice_design, practice_run, scorecard
from .attacks import HOLDS, Attack, next_attack
from .graph import Graph, apply_ops
from .guide import available, page_view
from .interpreter import InterpreterError, interpret, mode, offline
from .languages import NAMES, Language, TranslationError, is_translated, translate
from .judge import JudgeError, Verdict, judge
from .lessons import lesson_for
from .limits import PER_CHECK, PER_DESIGN, PER_PHOTO, PER_SCORECARD, LimitReached, limits
from .notes import MAX_PHOTO_BYTES, NotesError, check_photo, read_notes
from .problems import DEFAULT, LINES, PROBLEMS, Problem, ProblemId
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


@app.get("/api/problems")
def problems() -> list[Problem]:
    return [p.model_copy(update={"guided": practice.ready(p.id)}) for p in PROBLEMS.values()]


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
        result = interpret(request.text, request.graph, PROBLEMS[request.problem].brief,
                           NAMES[request.language][0])
    except LimitReached as error:
        result = offline(request.text, request.graph)
        notice = f"{error} You can keep going in basic mode, which understands simple sentences that name the parts."
    except InterpreterError as error:
        raise HTTPException(502, str(error)) from error
    graph, skipped = apply_ops(request.graph, result.ops)
    reply = shorten(in_language(shorten(result.reply), request.language, http.state.session))
    return SayResponse(graph=graph, reply=reply, signature=sign(reply), notice=notice, skipped=skipped)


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
        return simulate(request.graph, PROBLEMS[request.problem].actions, request.traffic, request.killed)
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
        card = scorecard.score(PROBLEMS[request.problem], request.graph, request.said, request.rounds)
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
        attack = next_attack(request.graph, PROBLEMS[request.problem].actions, request.used)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return NextAttackResponse(attack=attack, signature=sign(attack.question) if attack else "")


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


class CheckRequest(NumbersRequest):
    task: str = Field(max_length=40)
    answer: str = Field(max_length=60)


def steps_for(problem_id: str) -> practice.Lesson:
    if not practice.ready(problem_id):
        raise HTTPException(404, "This problem can't be built step by step yet.")
    return practice.lesson(problem_id)


@app.get("/api/practice/{problem_id}")
def practice_steps(problem_id: str) -> dict:
    return practice.view(steps_for(problem_id)) | {
        "design": practice_design.ready(problem_id), "run": practice_run.ready(problem_id)}


@app.post("/api/practice/{problem_id}/numbers")
def practice_numbers(problem_id: str, request: NumbersRequest) -> list[dict]:
    """Hints, answers and what they mean, worked out from the learner's own assumptions."""
    lesson = steps_for(problem_id)
    try:
        return practice.tasks(lesson, request.assumptions)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@app.post("/api/practice/{problem_id}/check")
def practice_check(problem_id: str, request: CheckRequest) -> practice.Checked:
    lesson = steps_for(problem_id)
    try:
        return practice.check(lesson, request.assumptions, request.task, request.answer)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


class DesignRequest(NumbersRequest):
    """What the learner decided in the first three steps."""
    target: float | None = None
    kept: list[int] = Field(max_length=20)


class TestRequest(DesignRequest):
    counts: practice_design.Counts


def design_for(problem_id: str) -> practice_design.DesignLesson:
    if not practice_design.ready(problem_id):
        raise HTTPException(404, "This part isn't ready yet.")
    return practice_design.design_lesson(problem_id)


@app.post("/api/practice/{problem_id}/design")
def practice_design_steps(problem_id: str, request: DesignRequest) -> dict:
    built = design_for(problem_id)
    try:
        return practice_design.view(built, practice_design.known(built, request.assumptions, request.target, request.kept))
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@app.post("/api/practice/{problem_id}/design/test")
def practice_design_test(problem_id: str, request: TestRequest) -> practice_design.Tested:
    """Runs the learner's own design with the learner's own numbers. No model is involved."""
    built = design_for(problem_id)
    try:
        return practice_design.test(built, practice_design.known(built, request.assumptions, request.target, request.kept), request.counts)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


class RunRequest(DesignRequest):
    counts: practice_design.Counts | None = None
    choices: dict[str, int] = Field(default_factory=dict, max_length=40)


@app.post("/api/practice/{problem_id}/run")
def practice_run_steps(problem_id: str, request: RunRequest) -> dict:
    if not practice_run.ready(problem_id):
        raise HTTPException(404, "This part isn't ready yet.")
    built = practice_run.run_lesson(problem_id)
    try:
        values = practice_design.known(built.design, request.assumptions, request.target, request.kept)
        return practice_run.view(built, practice_run.known(built, values, request.counts, request.choices))
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@app.get("/api/practice/{problem_id}/diagram")
def complete_diagram(problem_id: str) -> dict:
    """Our own complete design, for comparing with at the end."""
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
