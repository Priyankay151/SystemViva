from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .attacks import HOLDS, Attack, next_attack
from .graph import Graph, apply_ops
from .interpreter import InterpreterError, interpret, mode
from .judge import JudgeError, Verdict, judge
from .lessons import lesson_for
from .problems import DEFAULT, PROBLEMS, Problem, ProblemId
from .simulate import SimResult, simulate
from .speech import MAX_AUDIO_BYTES, MAX_SPOKEN, Language, SpeechError, shorten, sign, speak, transcribe

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
app = FastAPI(title="SystemViva")


class SayRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    graph: Graph = Field(default_factory=Graph)
    problem: ProblemId = DEFAULT


class SayResponse(BaseModel):
    graph: Graph
    reply: str
    signature: str  # lets the browser ask /api/speak to say this reply
    skipped: list[str]


class SpeakRequest(BaseModel):
    text: str = Field(min_length=1, max_length=MAX_SPOKEN)
    signature: str = Field(max_length=64)


class AttackRequest(BaseModel):
    graph: Graph
    problem: ProblemId = DEFAULT
    traffic: float = Field(default=1, ge=1, le=100)
    killed: list[str] = Field(default_factory=list, max_length=30)


class JudgeRequest(AttackRequest):
    answer: str = Field(min_length=1, max_length=1000)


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


@app.get("/api/status")
def status() -> dict:
    return {"mode": mode()}


@app.get("/api/problems")
def problems() -> list[Problem]:
    return list(PROBLEMS.values())


@app.post("/api/say")
def say(request: SayRequest) -> SayResponse:
    try:
        result = interpret(request.text, request.graph, PROBLEMS[request.problem].brief)
    except InterpreterError as error:
        raise HTTPException(502, str(error)) from error
    graph, skipped = apply_ops(request.graph, result.ops)
    reply = shorten(result.reply)
    return SayResponse(graph=graph, reply=reply, signature=sign(reply), skipped=skipped)


@app.post("/api/transcribe")
async def transcribe_audio(request: Request, language: Language = "en-IN") -> dict:
    """The body is the raw recording, so no form-parsing dependency is needed."""
    audio = bytearray()
    async for chunk in request.stream():
        audio += chunk
        if len(audio) > MAX_AUDIO_BYTES:  # stop reading; transcribe() rejects it before Sarvam is called
            break
    try:
        text = await run_in_threadpool(transcribe, bytes(audio), request.headers.get("content-type", ""), language)
    except SpeechError as error:
        raise HTTPException(error.status, str(error)) from error
    return {"text": text}


@app.post("/api/speak")
def speak_reply(request: SpeakRequest) -> Response:
    try:
        return Response(speak(request.text, request.signature), media_type="audio/mpeg")
    except SpeechError as error:
        raise HTTPException(error.status, str(error)) from error


def run(request: AttackRequest) -> SimResult:
    try:
        return simulate(request.graph, base_rps=PROBLEMS[request.problem].normal_rps, traffic=request.traffic,
                        killed=request.killed)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@app.post("/api/judge")
def judge_answer(request: JudgeRequest) -> Verdict:
    """Runs the simulator again, so the facts never come from the browser."""
    try:
        return judge(request.answer, request.graph, run(request), request.traffic, request.killed)
    except JudgeError as error:
        raise HTTPException(error.status, str(error)) from error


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
        attack = next_attack(request.graph, PROBLEMS[request.problem].normal_rps, request.used)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    return NextAttackResponse(attack=attack, signature=sign(attack.question) if attack else "")


@app.get("/")
def home() -> FileResponse:
    return FileResponse(ROOT / "static" / "index.html")


app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")
