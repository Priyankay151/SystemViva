"""The architecture diagram: a small directed graph changed only through checked operations."""
import re
from typing import Literal

from pydantic import BaseModel, Field

NodeType = Literal["client", "cdn", "load_balancer", "service", "cache", "database", "queue", "worker", "storage"]
MAX_NODES = 30


class Node(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    type: NodeType
    label: str = Field(min_length=1, max_length=40)
    replicas: int = Field(default=1, ge=1, le=50)
    shards: int = Field(default=1, ge=1, le=50)  # databases only; each shard has this many replicas
    standby: bool = False  # databases only; the spare copies wait to take over and answer no reads


class Edge(BaseModel):
    source: str
    target: str


class Graph(BaseModel):
    nodes: list[Node] = Field(default_factory=list, max_length=MAX_NODES)
    edges: list[Edge] = Field(default_factory=list, max_length=200)

    def node(self, node_id: str) -> Node | None:
        return next((n for n in self.nodes if n.id == node_id), None)

    def targets(self, node_id: str) -> list[str]:
        return [e.target for e in self.edges if e.source == node_id]


class Op(BaseModel):
    op: Literal["add_node", "remove_node", "connect", "disconnect", "set_replicas", "set_shards", "set_standby"]
    id: str = ""  # node to add, remove or resize
    type: NodeType | None = None
    label: str = ""
    replicas: int = 1
    shards: int = 1
    standby: bool = False
    source: str = ""
    target: str = ""


def copies(node: Node) -> str:
    if node.shards > 1:
        return f"{node.shards} shards, {node.replicas} {'copies' if node.replicas > 1 else 'copy'} each"
    return f"1 primary and {node.replicas - 1} standby" if node.standby else str(node.replicas)


def say_back(before: Graph, after: Graph) -> str:
    """What was understood, with the counts, so the learner can spot a misheard design."""
    parts = [f"{n.label}: {copies(n)}." for n in after.nodes if n.type != "client"]
    if not parts:
        return ""
    start = "I understood this." if after != before else "I didn't hear a change, so your design stays the same."
    listed = " ".join(parts)
    if len(listed) > 160:  # too long to say aloud; the diagram shows it
        listed = "The counts are in the diagram."
    return f"{start} {listed} Is that right? Say yes, or tell me what to change."


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")[:40]


def reaches(graph: Graph, start: str, goal: str) -> bool:
    stack, seen = [start], set()
    while stack:
        current = stack.pop()
        if current == goal:
            return True
        if current not in seen:
            seen.add(current)
            stack.extend(graph.targets(current))
    return False


def apply_ops(graph: Graph, ops: list[Op]) -> tuple[Graph, list[str]]:
    """Return a new graph plus a note for every operation that was skipped."""
    g = graph.model_copy(deep=True)
    skipped: list[str] = []
    for op in ops:
        node_id, source, target = slug(op.id), slug(op.source), slug(op.target)
        if op.op == "add_node":
            if not node_id or op.type is None:
                skipped.append("A new part had no name or type.")
            elif g.node(node_id):
                skipped.append(f"{node_id} is already in the diagram.")
            elif len(g.nodes) >= MAX_NODES:
                skipped.append(f"The diagram is limited to {MAX_NODES} parts.")
            else:
                g.nodes.append(Node(id=node_id, type=op.type, label=(op.label or op.id)[:40],
                                    replicas=min(max(op.replicas, 1), 50),
                                    shards=min(max(op.shards, 1), 50) if op.type == "database" else 1))
        elif op.op in ("remove_node", "set_replicas", "set_shards", "set_standby"):
            node = g.node(node_id)
            if not node:
                skipped.append(f"{op.id or 'A part'} is not in the diagram.")
            elif op.op == "set_replicas":
                node.replicas = min(max(op.replicas, 1), 50)
                node.standby = node.standby and node.replicas > 1
            elif op.op == "set_standby":
                if node.type == "database":
                    node.replicas, node.standby = min(max(op.replicas, 1), 50), op.standby
            elif op.op == "set_shards" and node.type != "database":
                skipped.append(f"Only a database can be split into shards, so {node.label} was left as it was.")
            elif op.op == "set_shards":
                node.shards = min(max(op.shards, 1), 50)
            else:
                g.nodes = [n for n in g.nodes if n.id != node_id]
                g.edges = [e for e in g.edges if node_id not in (e.source, e.target)]
        elif op.op == "connect":
            if not g.node(source) or not g.node(target):
                skipped.append(f"Could not connect {op.source} to {op.target}: one of them is missing.")
            elif target in g.targets(source) or source in g.targets(target):
                continue  # already there, or only the reply travelling back
            elif reaches(g, target, source):
                skipped.append(f"Skipped {source} to {target}: it would create a loop.")
            else:
                g.edges.append(Edge(source=source, target=target))
        elif op.op == "disconnect":
            g.edges = [e for e in g.edges if (e.source, e.target) != (source, target)]
    return g, skipped
