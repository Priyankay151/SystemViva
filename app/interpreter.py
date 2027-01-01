"""Turns what the user says into diagram operations, with Sarvam 105B or a small offline parser."""
import json
import os
import re
from typing import get_args

from pydantic import BaseModel, Field, ValidationError

from .graph import Edge, Graph, Node, NodeType, Op, apply_ops, slug

MODEL = "sarvam-105b"


class Interpretation(BaseModel):
    ops: list[Op] = Field(default_factory=list, max_length=210)
    reply: str = ""


class Part(BaseModel):
    id: str
    type: NodeType
    label: str = ""
    replicas: int = 1
    shards: int = 1


class Resize(BaseModel):
    id: str
    replicas: int


class Split(BaseModel):
    id: str
    shards: int


class ModelReply(BaseModel):
    """What the model fills in. Connections have their own field because, in one mixed list, it often left them out."""
    remove_parts: list[str] = Field(default_factory=list, max_length=30)
    disconnect: list[Edge] = Field(default_factory=list, max_length=60)
    add_parts: list[Part] = Field(default_factory=list, max_length=30)
    set_replicas: list[Resize] = Field(default_factory=list, max_length=30)
    set_shards: list[Split] = Field(default_factory=list, max_length=30)
    connect: list[Edge] = Field(default_factory=list, max_length=60)
    reply: str = ""

    def to_interpretation(self) -> Interpretation:
        return Interpretation(reply=self.reply, ops=[
            *(Op(op="remove_node", id=i) for i in self.remove_parts),
            *(Op(op="disconnect", source=e.source, target=e.target) for e in self.disconnect),
            *(Op(op="add_node", **part.model_dump()) for part in self.add_parts),
            *(Op(op="set_replicas", id=x.id, replicas=x.replicas) for x in self.set_replicas),
            *(Op(op="set_shards", id=x.id, shards=x.shards) for x in self.set_shards),
            *(Op(op="connect", source=e.source, target=e.target) for e in self.connect),
        ])


_COPY_WORDS = {"second", "secondary", "backup", "standby", "spare", "extra", "copy", "replica"}


def _without_copy_words(text: str) -> str:
    return "_".join(w for w in slug(text).split("_") if w not in _COPY_WORDS and not w.isdigit())


def merge_copies(result: Interpretation, graph: Graph) -> Interpretation:
    """Turn "Load Balancer 2" into one more copy of Load Balancer: a copy is a replica, not a new part."""
    removed = {slug(op.id) for op in result.ops if op.op == "remove_node"}
    parts = {n.id: (n.type, n.label, n.replicas) for n in graph.nodes if n.id not in removed}
    asked = {slug(op.id): op.replicas for op in result.ops if op.op == "set_replicas"}  # totals the model gave
    same: dict[str, str] = {}  # id of a copy -> id of the part it is a copy of
    extra: dict[str, int] = {}
    kept: list[Op] = []
    for op in result.ops:
        node_id = slug(op.id)
        if op.op == "add_node" and node_id not in parts:
            names = {_without_copy_words(op.id), _without_copy_words(op.label)}
            alike = [i for i, (kind, _, _) in parts.items() if kind == op.type]
            match = next((i for i in alike if names & {_without_copy_words(i), _without_copy_words(parts[i][1])} - {""}), None)
            marked = _without_copy_words(op.id) != node_id or _without_copy_words(op.label) != slug(op.label)
            if marked and not match and len(alike) == 1:
                match = alike[0]  # "a backup cache" when the only cache is called Redis
            if marked and match:
                same[node_id] = match
                extra[match] = extra.get(match, 0) + max(op.replicas, 1)
                continue
            parts[node_id] = (op.type, op.label, op.replicas)
        kept.append(op)
    if not same:
        return result
    ops: list[Op] = []
    for op in kept:
        if op.op == "set_replicas" and slug(op.id) in same or op.op == "disconnect" and {slug(op.source), slug(op.target)} & {*same}:
            continue
        if op.op == "connect":
            source, target = (same.get(slug(i), slug(i)) for i in (op.source, op.target))
            if source == target:
                continue
            op = op.model_copy(update={"source": source, "target": target})
        ops.append(op)
    totals = [Op(op="set_replicas", id=i, replicas=max(parts[i][2], 1) + n) for i, n in extra.items() if asked.get(i, 0) <= parts[i][2]]  # a total that adds nothing is a mistake
    return Interpretation(ops=ops + totals, reply=result.reply)


_SHARD = re.compile(r"shards?|partitions?")


def merge_shards(result: Interpretation, graph: Graph) -> Interpretation:
    """Turn "Shard 1" and "Shard 2" into one database with 2 shards, because the simulator splits traffic by shards."""
    pieces = [op for op in result.ops if op.op == "add_node" and op.type == "database" and not graph.node(slug(op.id))
              and any(_SHARD.fullmatch(w) for w in slug(f"{op.id} {op.label}").split("_"))]
    if len(pieces) < 2:
        return result
    ids = {slug(op.id) for op in pieces}
    whole = [n.id for n in graph.nodes if n.type == "database"]
    whole += [slug(op.id) for op in result.ops if op.op == "add_node" and op.type == "database" and slug(op.id) not in ids]
    if len(whole) > 1:
        return result  # it isn't clear which database was split
    home, ops = whole[0] if whole else "database", []
    for op in result.ops:
        if op in pieces or slug(op.id) in ids or op.op == "remove_node" and slug(op.id) == home:
            continue
        if op.op == "disconnect" and home in (slug(op.source), slug(op.target)):
            continue
        if op.op == "connect":
            source, target = (home if slug(i) in ids else slug(i) for i in (op.source, op.target))
            if source == target:
                continue
            op = op.model_copy(update={"source": source, "target": target})
        ops.append(op)
    # A new database has to exist before anything is connected to it.
    first = [] if whole else [Op(op="add_node", id=home, type="database", label="Database", replicas=max(p.replicas for p in pieces))]
    return Interpretation(ops=[*first, *ops, Op(op="set_shards", id=home, shards=len(pieces))], reply=result.reply)


_PRODUCTS = re.compile(r"nginx|haproxy|redis|memcached|kafka|rabbitmq|sqs|s3|postgres(?:ql)?|mysql|mongo(?:db)?|cassandra|dynamodb",
                       re.IGNORECASE)
_PLAIN = {"load_balancer": "Load Balancer", "cache": "Cache", "queue": "Queue", "database": "Database", "storage": "Storage"}


def plain_names(result: Interpretation, text: str, graph: Graph) -> Interpretation:
    """If the learner said "load balancer" and the model wrote "Nginx", use the learner's word."""
    said, taken = text.lower(), {n.id for n in graph.nodes} | {slug(op.id) for op in result.ops if op.op == "add_node"}
    ids, words = {}, {}  # model's id -> plain id, product -> plain name
    for op in result.ops:
        plain, product = _PLAIN.get(op.type or ""), _PRODUCTS.search(f"{op.id} {op.label}")
        if (op.op == "add_node" and plain and product and product[0].lower() not in said
                and plain.lower() in said and slug(plain) not in taken):
            ids[slug(op.id)], words[product[0].lower()] = plain, plain.lower()
            taken.add(slug(plain))
    if not ids:
        return result

    def rename(op: Op) -> Op:
        changed = {f: slug(ids[slug(getattr(op, f))]) for f in ("id", "source", "target") if slug(getattr(op, f)) in ids}
        if op.op == "add_node" and slug(op.id) in ids:
            changed["label"] = ids[slug(op.id)]
        return op.model_copy(update=changed)

    reply = _PRODUCTS.sub(lambda m: words.get(m[0].lower(), m[0]), result.reply)
    return Interpretation(ops=[rename(op) for op in result.ops], reply=reply[:1].upper() + reply[1:])


# Words that show the learner did mention a part. Wide on purpose: speech recognition may write Redis as "radius".
_HINTS = {"cache": r"cach|cash|redis|radi[su]|memcache|valkey|in.?memory", "queue": r"queue|kafka|cough|rabbit|sqs|kinesis|pub.?sub|broker|messag|event|stream|async",
          "cdn": r"cdn|content delivery|cloud ?front|cloudflare|akamai|fastly|\bedge", "worker": r"worker|consumer|background|\bjobs?\b|process",
          "storage": r"\bs3\b|storage|blob|bucket|file|image|photo|video|media|object"}


def drop_unsaid(result: Interpretation, text: str, graph: Graph) -> Interpretation:
    """Leaves out an extra part, such as a cache, that the learner never mentioned. The model sometimes adds one."""
    if any(ord(c) > 0x0900 and c.isalpha() for c in text):
        return result  # these words are only in Latin letters
    said = text.lower()

    def unsaid(op: Op) -> bool:
        names = [w for w in re.findall(r"[a-z]{3,}", f"{op.label} {op.id}".lower().replace("_", " "))]
        return (op.op == "add_node" and op.type in _HINTS and not graph.node(slug(op.id))
                and not re.search(_HINTS[op.type], said) and not any(w in said for w in names))

    gone = {slug(op.id) for op in result.ops if unsaid(op)}
    if not gone:
        return result
    into = {slug(op.source) for op in result.ops if op.op == "connect" and slug(op.target) in gone}
    out = {slug(op.target) for op in result.ops if op.op == "connect" and slug(op.source) in gone}
    return Interpretation(reply=result.reply, ops=[
        op for op in result.ops if not {slug(op.id), slug(op.source), slug(op.target)} & gone
        and not (op.op == "disconnect" and slug(op.source) in into and slug(op.target) in out)])  # it only made room for the dropped part


_STANDBY = re.compile(r"((?:[\w']+\s+){0,4})stand[- ]?b(?:ys?|ies)\b(?:\s+(load balancer|app|server|cache|redis|nginx))?", re.I)
_REFUSED = re.compile(r"\b(no|not|without|remove|drop|don'?t|never|skip|nahi|nahin)\b", re.I)
_OTHER_PART = re.compile(r"\b(balancers?|app|servers?|cache|redis|nginx|queue|kafka|workers?)\b", re.I)
_DATABASE = re.compile(r"\b(primary|database|db|postgres\w*|mysql|mongo\w*|cassandra)\b", re.I)
_HOW_MANY = {"two": 2, "do": 2, "three": 3, "teen": 3}


def add_standby(result: Interpretation, text: str, graph: Graph) -> Interpretation:
    """A standby waits to take over and answers no reads. The model has no field for that, so it is read from the text."""
    after, _ = apply_ops(graph, result.ops)
    databases = [n for n in after.nodes if n.type == "database"]
    if len(databases) != 1:
        return result  # it isn't clear which database is meant
    [database] = databases
    reads = re.search(r"read[- ]?replicas?", text, re.I)
    found = [m for m in _STANDBY.finditer(text) if not m[2] and not _REFUSED.search(m[1])
             and (_DATABASE.search(m[1]) or not _OTHER_PART.search(m[1]))]
    if found and not reads:
        numbers = re.findall(r"\d+|[a-z]+", found[0][1].lower())[-2:]  # "two standbys", "two hot standbys"
        count = next((int(w) if w.isdigit() else _HOW_MANY[w] for w in numbers if w.isdigit() or w in _HOW_MANY), 1)
        change = Op(op="set_standby", id=database.id, standby=True, replicas=max(database.replicas, count + 1))
    elif reads and database.standby:
        change = Op(op="set_standby", id=database.id, standby=False, replicas=database.replicas)
    else:
        return result
    return Interpretation(ops=[*result.ops, change], reply=result.reply)


class InterpreterError(Exception):
    pass


PROMPT = """You are SystemViva, a friendly but tough system design interviewer. The candidate usually speaks English, but may use an Indian language or a mix.
Convert ONLY what the candidate said into changes to the architecture diagram, and ask one short follow-up question.

Rules:
- Never add parts the candidate did not mention. If nothing should change, return empty lists.
- Use a product name such as Nginx or MySQL only if the candidate said it. If they said "load balancer" or "database", the label is Load Balancer or Database.
- Ids are lowercase_with_underscores. Reuse ids that are already in the diagram.
- Connections point in the direction requests travel.
- Types: a CDN is always cdn, never cache. Nginx is load_balancer. Redis and Memcached are cache. Kafka and RabbitMQ are queue. S3 and anything that keeps files, images or videos are storage. Postgres, MySQL, MongoDB and Cassandra are database. Users, apps on phones and browsers are client.
- Always fill in connect as well as add_parts. "A hits B", "A then B", "A goes to B", "A uses B" and "A writes to B" each mean connect A to B. A new part with no connection is almost always a mistake.
- Workers read from a queue, so connect the queue to the worker.
- To put a new part between two connected parts, disconnect only those two, then connect through the new part. Every other connection stays.
- "two app servers" or "2 replicas" means one part with replicas 2.
- More copies of a part already in the diagram ("a second X", "one more X", "एक और X", "three copies of X", "a backup X") means set_replicas with the new total. Never add_parts for them, and leave the connections alone.
- Shards or partitions of a database mean one database part with shards set, never one part per shard. For a database already in the diagram, use set_shards with the total. Shards are not copies, so leave replicas alone unless copies are mentioned too: "two shards with three copies each" means shards 2 and replicas 3.
- An app that uses a cache and a database connects to both.
- Speech recognition may mangle terms: "radius" can mean Redis, "cough ka" can mean Kafka.
- Write every id and label in English, whatever language the candidate speaks.
- reply: at most 30 words. Do not give away the answer. {reply_language}"""
_REPLY_IN_ENGLISH = "Write it in English, unless the candidate spoke mainly in another language; then use that one."
_REPLY_IN = ("Write it in everyday {0}, using the {1} script and never {0} words in English letters. "
             "Only technical terms such as cache stay in English.")
_SCRIPTS = {"Hindi": "Devanagari", "Marathi": "Devanagari", "Punjabi": "Gurmukhi"}  # others share the language's name

# Worked examples: without them the model tends to list parts and forget the connections.
_EXAMPLES = [
    ("Users go to nginx, then three API servers that use Memcached and MySQL", Graph(), ModelReply(
        add_parts=[Part(id="users", type="client", label="Users"),
                   Part(id="nginx", type="load_balancer", label="Nginx"),
                   Part(id="api_server", type="service", label="API Server", replicas=3),
                   Part(id="memcached", type="cache", label="Memcached"),
                   Part(id="mysql", type="database", label="MySQL")],
        connect=[Edge(source="users", target="nginx"), Edge(source="nginx", target="api_server"),
                 Edge(source="api_server", target="memcached"), Edge(source="api_server", target="mysql")],
        reply="What happens to MySQL if Memcached goes down?")),
    ("Run two copies of the API and send its writes through RabbitMQ to a worker", Graph(
        nodes=[Node(id="api", type="service", label="API"), Node(id="memcached", type="cache", label="Memcached"),
               Node(id="mysql", type="database", label="MySQL")],
        edges=[Edge(source="api", target="memcached"), Edge(source="api", target="mysql")]), ModelReply(
            disconnect=[Edge(source="api", target="mysql")],
            add_parts=[Part(id="rabbitmq", type="queue", label="RabbitMQ"),
                       Part(id="worker", type="worker", label="Worker")],
            set_replicas=[Resize(id="api", replicas=2)],
            connect=[Edge(source="api", target="rabbitmq"), Edge(source="rabbitmq", target="worker"),
                     Edge(source="worker", target="mysql")],
            reply="How would you notice the worker falling behind?")),
    ("Add a second API server and keep four copies of MySQL", Graph(
        nodes=[Node(id="api", type="service", label="API"), Node(id="mysql", type="database", label="MySQL")],
        edges=[Edge(source="api", target="mysql")]), ModelReply(
            set_replicas=[Resize(id="api", replicas=2), Resize(id="mysql", replicas=4)],
            reply="How do the copies of MySQL stay in step?")),
    ("Split MySQL into four shards", Graph(
        nodes=[Node(id="api", type="service", label="API"), Node(id="mysql", type="database", label="MySQL")],
        edges=[Edge(source="api", target="mysql")]), ModelReply(
            set_shards=[Split(id="mysql", shards=4)], reply="How do you choose which shard a row goes to?")),
]


def _turn(text: str, graph: Graph) -> str:
    return f"Current diagram:\n{graph.model_dump_json()}\n\nCandidate said:\n{text}"


def build_messages(text: str, graph: Graph, problem: str = "", language: str = "English") -> list[dict]:
    about = (f"\n\nThe candidate was asked to: {problem}\nUse this only to make your question relevant. "
             "It is not something the candidate said, so never add parts because of it.") if problem else ""
    reply_language = _REPLY_IN_ENGLISH if language == "English" else _REPLY_IN.format(language, _SCRIPTS.get(language, language))
    messages = [{"role": "system", "content": PROMPT.format(reply_language=reply_language) + about}]
    for said, before, answer in _EXAMPLES:
        messages += [{"role": "user", "content": _turn(said, before)},
                     {"role": "assistant", "content": answer.model_dump_json()}]
    return messages + [{"role": "user", "content": _turn(text, graph)}]

_TEXT = {"type": "string"}
_COUNT = {"type": "integer"}


def _list_of(**fields: dict) -> dict:
    return {"type": "array", "items": _object(**fields)}


def _object(**fields: dict) -> dict:
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


SCHEMA = _object(
    remove_parts={"type": "array", "items": _TEXT},
    disconnect=_list_of(source=_TEXT, target=_TEXT),
    add_parts=_list_of(id=_TEXT, type={"type": "string", "enum": list(get_args(NodeType))}, label=_TEXT, replicas=_COUNT, shards=_COUNT),
    set_replicas=_list_of(id=_TEXT, replicas=_COUNT),
    set_shards=_list_of(id=_TEXT, shards=_COUNT),
    connect=_list_of(source=_TEXT, target=_TEXT),
    reply=_TEXT,
)


def mode() -> str:
    return "sarvam" if os.environ.get("SARVAM_API_KEY") else "offline"


def sarvam_failure(error: Exception) -> str:
    """A message for the learner, with a hint for the failures we know how to fix."""
    status = getattr(error, "status_code", None)
    hint = {401: "Check SARVAM_API_KEY in .env.", 403: "Check SARVAM_API_KEY in .env.",
            402: "Your Sarvam credits have run out.",
            429: "Too many requests. Wait a few seconds and try again."}.get(status, "")
    return f"Sarvam request failed ({status or type(error).__name__}). {hint}".strip()


def interpret(text: str, graph: Graph, problem: str = "", language: str = "English") -> Interpretation:
    return with_sarvam(text, graph, problem, language) if mode() == "sarvam" else offline(text, graph)


def problem_with(result: Interpretation, graph: Graph) -> str:
    """Spot an answer that is valid but probably incomplete. Returns "" if it looks fine."""
    after, _ = apply_ops(graph, result.ops)
    if not after.nodes:
        return "The diagram is still empty. If the candidate named any parts, add and connect them."
    if result.ops and after == graph:
        return ("Those changes leave the diagram exactly as it was. If the candidate asked for one more copy of a "
                "part, set_replicas needs the new total, and for shards, set_shards does. If nothing should change, return empty lists.")
    joined = {i for e in after.edges for i in (e.source, e.target)}
    already_loose = {n.id for n in graph.nodes} - {i for e in graph.edges for i in (e.source, e.target)}
    loose = [n.id for n in after.nodes if n.id not in joined | already_loose]
    if loose and len(after.nodes) > 1:
        return (f"These parts are now not connected to anything: {', '.join(loose)}. Answer again in full, "
                "with every connection the candidate described, and without disconnecting anything they did not "
                "mention. Leave a part loose only if that is what they described.")
    return ""


def with_sarvam(text: str, graph: Graph, problem: str = "", language: str = "English") -> Interpretation:
    """Ask once, check the answer, and ask once more if it looks incomplete."""
    messages = build_messages(text, graph, problem, language)
    content = ask_sarvam(messages)

    def checked(answer: str) -> Interpretation:
        result = drop_unsaid(plain_names(parse_reply(answer), text, graph), text, graph)
        return add_standby(merge_copies(merge_shards(result, graph), graph), text, graph)

    first = checked(content)
    problem = problem_with(first, graph)
    if not problem:
        return first
    try:
        second = checked(ask_sarvam([*messages, {"role": "assistant", "content": content},
                                     {"role": "user", "content": problem}]))
    except InterpreterError:
        return first  # incomplete is still more useful than an error
    return first if first.ops and not second.ops else second


def ask_sarvam(messages: list[dict], name: str = "diagram_change", schema: dict = SCHEMA) -> str:
    from sarvamai import SarvamAI

    client = SarvamAI(api_subscription_key=os.environ["SARVAM_API_KEY"], timeout=60)
    try:
        response = client.chat.completions_v2(
            model=MODEL,
            messages=messages,
            temperature=0.1,
            reasoning_effort="low",
            max_tokens=4000,
            response_format={"type": "json_schema",
                             "json_schema": {"name": name, "strict": True, "schema": schema}},
        )
    except Exception as error:
        # Log no response body: it could contain the learner's words.
        print(f"Sarvam call failed: {type(error).__name__} status={getattr(error, 'status_code', None)}")
        raise InterpreterError(sarvam_failure(error)) from error
    return response.choices[0].message.content or ""


def parse_reply(content: str) -> Interpretation:
    start, end = content.find("{"), content.rfind("}")
    try:
        return ModelReply.model_validate(json.loads(content[start:end + 1])).to_interpretation()
    except (ValueError, ValidationError) as error:
        raise InterpreterError("Sarvam's answer was not a valid diagram change. Try rephrasing.") from error


_WORDS = [
    ("load_balancer", "Load Balancer", r"load balancer|\blb\b|nginx"),
    ("cdn", "CDN", r"\bcdn\b|cloudfront"),
    ("cache", "Redis Cache", r"redis|\bcaches?\b|memcached"),
    ("queue", "Queue", r"kafka|rabbitmq|\bsqs\b|\bqueues?\b"),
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
    # Workers fill the cache and the database, but it is the app server that reads them.
    app = next((i for i, kind in path if kind == "service"), "")
    if app and any(kind in ("queue", "worker") for _, kind in path):
        after = path[[i for i, _ in path].index(app) + 1:]
        ops += [Op(op="connect", source=app, target=i) for i, kind in after if kind in ("cache", "database")
                and not any(o.op == "connect" and (o.source, o.target) == (app, i) for o in ops)]
    split = re.search(r"(\w+) (?:database |db )?(?:shards?|partitions?)\b", lowered)
    count = split and (int(split[1]) if split[1].isdigit() else _NUMBERS.get(split[1]))
    stored = next((i for i, kind in path if kind == "database"), next((n.id for n in graph.nodes if n.type == "database"), ""))
    if count and stored:
        ops = [o.model_copy(update={"replicas": 1}) if o.op == "add_node" and o.id == stored and re.search(r"(?:database|db) (?:shards?|partitions?)\b", lowered)
               else o for o in ops if not (o.op == "set_replicas" and o.id == stored)]  # "5 database shards" isn't 5 copies
        ops.append(Op(op="set_shards", id=stored, shards=count))
    reply = "Diagram updated. What fails first if traffic grows 10x?" if ops else "I didn't catch any parts. Try: client, load balancer, 2 app servers, Redis, database."
    return Interpretation(ops=ops, reply=reply)
