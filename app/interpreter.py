"""Turns what the user says into diagram operations, with Sarvam 105B or a small offline parser."""
import json
import os
import re

from pydantic import BaseModel, Field, ValidationError

from .graph import Graph, Op, slug

MODEL = "sarvam-105b"


class Interpretation(BaseModel):
    ops: list[Op] = Field(default_factory=list, max_length=40)
    reply: str = ""


class InterpreterError(Exception):
    pass


PROMPT = """You are SystemViva, a friendly but tough system design interviewer. The candidate usually speaks English, but may use an Indian language or a mix.
Convert ONLY what the candidate said into operations on the architecture diagram, and ask one short follow-up question.

Rules:
- Never add parts the candidate did not mention. If nothing should change, return an empty ops list.
- Ids are lowercase_with_underscores. Reuse ids that are already in the diagram.
- Add a part before connecting it. Edges point in the direction requests travel.
- "two app servers" or "2 replicas" means one part with replicas 2.
- An app that uses a cache and a database connects to both.
- Speech recognition may mangle terms: "radius" can mean Redis, "cough ka" can mean Kafka.
- For unused fields, use "" for text, 1 for replicas and null for type.
- reply: at most 30 words, in English, unless the candidate spoke mainly in another language; then use that one. Do not give away the answer."""

_TYPES = ["client", "cdn", "load_balancer", "service", "cache", "database", "queue", "worker", "storage", None]
_TEXT = {"type": "string"}
_OP = {
    "type": "object",
    "properties": {
        "op": {"type": "string", "enum": ["add_node", "remove_node", "connect", "disconnect", "set_replicas"]},
        "id": _TEXT, "type": {"type": ["string", "null"], "enum": _TYPES}, "label": _TEXT,
        "replicas": {"type": "integer"}, "source": _TEXT, "target": _TEXT,
    },
    "required": ["op", "id", "type", "label", "replicas", "source", "target"],
    "additionalProperties": False,
}
SCHEMA = {
    "type": "object",
    "properties": {"ops": {"type": "array", "items": _OP}, "reply": _TEXT},
    "required": ["ops", "reply"],
    "additionalProperties": False,
}


def mode() -> str:
    return "sarvam" if os.environ.get("SARVAM_API_KEY") else "offline"


def sarvam_failure(error: Exception) -> str:
    """A message for the learner, with a hint for the failures we know how to fix."""
    status = getattr(error, "status_code", None)
    hint = {401: "Check SARVAM_API_KEY in .env.", 403: "Check SARVAM_API_KEY in .env.",
            402: "Your Sarvam credits have run out.",
            429: "Too many requests. Wait a few seconds and try again."}.get(status, "")
    return f"Sarvam request failed ({status or type(error).__name__}). {hint}".strip()


def interpret(text: str, graph: Graph) -> Interpretation:
    return with_sarvam(text, graph) if mode() == "sarvam" else offline(text, graph)


def with_sarvam(text: str, graph: Graph) -> Interpretation:
    from sarvamai import SarvamAI

    client = SarvamAI(api_subscription_key=os.environ["SARVAM_API_KEY"], timeout=60)
    try:
        response = client.chat.completions_v2(
            model=MODEL,
            messages=[
                {"role": "system", "content": PROMPT},
                {"role": "user", "content": f"Current diagram:\n{graph.model_dump_json()}\n\nCandidate said:\n{text}"},
            ],
            temperature=0.1,
            reasoning_effort="low",
            max_tokens=4000,
            response_format={"type": "json_schema",
                             "json_schema": {"name": "diagram_change", "strict": True, "schema": SCHEMA}},
        )
    except Exception as error:
        print(f"Sarvam call failed: {type(error).__name__} status={getattr(error, 'status_code', None)} "
              f"body={getattr(error, 'body', '')}")
        raise InterpreterError(sarvam_failure(error)) from error
    return parse_reply(response.choices[0].message.content or "")


def parse_reply(content: str) -> Interpretation:
    start, end = content.find("{"), content.rfind("}")
    try:
        return Interpretation.model_validate(json.loads(content[start:end + 1]))
    except (ValueError, ValidationError) as error:
        raise InterpreterError("Sarvam's answer was not a valid diagram change. Try rephrasing.") from error


_WORDS = [
    ("load_balancer", "Load Balancer", r"load balancer|\blb\b|nginx"),
    ("cdn", "CDN", r"\bcdn\b|cloudfront"),
    ("cache", "Redis Cache", r"redis|\bcache\b|memcached"),
    ("queue", "Queue", r"kafka|rabbitmq|\bsqs\b|\bqueue\b"),
    ("worker", "Worker", r"\bworkers?\b|consumers?"),
    ("database", "Database", r"postgres|mysql|mongo\w*|database|\bdb\b"),
    ("storage", "Storage", r"\bs3\b|blob|\bstorage\b"),
    ("service", "App Server", r"app servers?|\bserver\b|\bservice\b|\bapi\b|\bapp\b|backend"),
    ("client", "Client", r"\bclients?\b|\busers?\b|browser|mobile"),
]
_NUMBERS = {"do": 2, "two": 2, "teen": 3, "three": 3, "char": 4, "four": 4}


def offline(text: str, graph: Graph) -> Interpretation:
    """Keyword parser for trying the app with no key: joins the parts in the order they are mentioned."""
    lowered = text.lower()
    found = []
    for kind, label, pattern in _WORDS:
        match = re.search(pattern, lowered)
        if match:
            before = lowered[:match.start()].split()
            word = before[-1] if before else ""
            count = int(word) if word.isdigit() else _NUMBERS.get(word, 1)
            found.append((match.start(), kind, label, count))
    ops, path = [], []
    for _, kind, label, count in sorted(found):
        existing = next((n for n in graph.nodes if n.type == kind), None)
        node_id = existing.id if existing else slug(label)
        if not existing:
            ops.append(Op(op="add_node", id=node_id, type=kind, label=label, replicas=max(count, 1)))
        elif count > 1:
            ops.append(Op(op="set_replicas", id=node_id, replicas=count))
        path.append((node_id, kind))
    for (source, kind), (target, _) in zip(path, path[1:]):
        if kind == "cache":  # apps usually talk to the cache and the database side by side
            source = next((i for i, k in reversed(path[:path.index((target, _))]) if k != "cache"), source)
        ops.append(Op(op="connect", source=source, target=target))
    reply = "Diagram updated. What fails first if traffic grows 10x?" if ops else "I didn't catch any parts. Try: client, load balancer, 2 app servers, Redis, database."
    return Interpretation(ops=ops, reply=reply)
