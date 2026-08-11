"""The only read gate into the whole-system model — three query verbs.

    map()      what this system is made of: axes, plus each axis's citizens,
               modules, and canon
    locate(x)  what X is, which axis owns it, where its canon is, who governs
               it, where its code lives
    impact(x)  what changing X touches: one-hop neighbours along edges

`locate` is the first landing point for `/brain` and the cockpit action window:
if it recognises the query it answers and routes, otherwise the old path runs.

Read-only with no write verbs, deliberately. To change the system, change the
declaring source: axes in `core/axes.yaml`, citizens in `<citizen>/domain.yaml`,
concepts in semantic cards, canon in design chapters. A writable whole-system
model instantly becomes a source of truth, which makes it a mother domain.

Like `infra/api.py` and `context/api.py`: read-only, no side effects, never
touches runtime state.
"""

import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
MODEL = os.path.join(HERE, ".gen", "system-model.v1.json")

_CACHE = {}


class ArchitectureModelError(RuntimeError):
    """The model could not be read. Never degrade silently: failing to load the
    whole-system view must be loud, not made to look like a simple system."""


def load(path=None):
    """The whole graph. Raises if unavailable, matching every domain's read gate."""
    target = path or MODEL
    if target not in _CACHE:
        try:
            with open(target, encoding="utf-8") as stream:
                _CACHE[target] = json.load(stream)
        except OSError as error:
            raise ArchitectureModelError(
                "系统模型读不到:%s(%s)—— 先跑 "
                "`python3 architecture/materialize/compile/model.py`" % (target, error)) from error
    return _CACHE[target]


def nodes(kind=None, path=None):
    items = load(path)["nodes"]
    return [n for n in items if kind is None or n["kind"] == kind]


def edges(rel=None, path=None):
    items = load(path)["edges"]
    return [e for e in items if rel is None or e["rel"] == rel]


def _index(path=None):
    return {n["id"]: n for n in load(path)["nodes"]}


# ── ① map ────────────────────────────────────────────────────────────────────

def map(path=None):          # noqa: A001 — a gate verb, deliberately shadowing the builtin
    """Every axis and the citizens, modules, canon, and concepts hanging off it."""
    graph = load(path)
    index = _index(path)
    by_axis = {}
    for edge in graph["edges"]:
        if edge["rel"] in ("belongs_to", "serves", "canon_of") and edge["to"].startswith("axis."):
            by_axis.setdefault(edge["to"], []).append(edge["from"])
    out = []
    for axis in sorted((n for n in graph["nodes"] if n["kind"] == "axis"),
                       key=lambda n: (n.get("meta") or {}).get("ordinal") or 99):
        members = {}
        for member_id in by_axis.get(axis["id"], []):
            member = index.get(member_id)
            if member:
                members.setdefault(member["kind"], []).append(member_id)
        out.append({"id": axis["id"], "ordinal": (axis.get("meta") or {}).get("ordinal"),
                    "name": axis["title"], "question": axis.get("summary", ""),
                    "canon": (axis.get("meta") or {}).get("canon"),
                    "members": {k: sorted(v) for k, v in sorted(members.items())}})
    return out


# ── ② locate ─────────────────────────────────────────────────────────────────

def _match(query, path=None):
    """Match a phrase, path, or tool name to nodes, returning every hit.

    Ordered strictest first: exact id, alias, title, source_ref path, substring.
    No fuzzy scoring — a wrong node is worse than "not found", which at least
    sends the caller to look it up.
    """
    text = str(query or "").strip()
    if not text:
        return []
    items = load(path)["nodes"]
    lowered = text.lower()

    exact = [n for n in items if n["id"] == text]
    if exact:
        return exact
    alias = [n for n in items
             if lowered in {str(a).lower() for a in (n.get("meta") or {}).get("aliases") or []}]
    if alias:
        return alias
    title = [n for n in items if str(n.get("title", "")).lower() == lowered]
    if title:
        return title
    by_path = [n for n in items
               if n.get("source_ref") and (text == n["source_ref"]
                                           or text.rstrip("/") == n["source_ref"].rstrip("/"))]
    if by_path:
        return by_path
    return [n for n in items
            if lowered in n["id"].lower() or lowered in str(n.get("title", "")).lower()]


def locate(query, path=None):
    """Answer five questions at once: what it is, which axis owns it, where its
    canon is, who governs it, and where its code lives."""
    index = _index(path)
    graph = load(path)
    hits = _match(query, path)
    if not hits:
        return {"query": query, "found": False,
                "hint": "没匹配到。试试 `architecture.map()` 看有哪些轴,"
                        "或用节点 id / 目录路径 / 概念别名再查一次。"}
    out = []
    for node in hits[:8]:
        axis, canon, managers, related = None, [], [], []
        for edge in graph["edges"]:
            if edge["from"] == node["id"] and edge["rel"] in ("belongs_to", "serves") \
                    and edge["to"].startswith("axis."):
                axis = edge["to"]
            # canon_of points from the canon to what it defines, so match the `to` end.
            if edge["to"] == node["id"] and edge["rel"] == "canon_of":
                canon.append(edge["from"])
            # An axis records its canon in node meta: it is the only self-declaring kind.
            if node["kind"] == "axis" and (node.get("meta") or {}).get("canon"):
                marker = "canon.%s" % node["meta"]["canon"]
                if marker not in canon and marker in index:
                    canon.append(marker)
            if edge["to"] == node["id"] and edge["rel"] == "manages":
                managers.append(edge["from"])
            if edge["from"] == node["id"] and edge["rel"] in ("part_of", "contains"):
                related.append(edge["to"])
        axis_node = index.get(axis) if axis else None
        out.append({
            "id": node["id"], "kind": node["kind"], "title": node["title"],
            "summary": node.get("summary", ""),
            "axis": {"id": axis, "name": axis_node["title"] if axis_node else None},
            "canon": [{"id": c, "file": (index.get(c) or {}).get("source_ref")}
                      for c in dict.fromkeys(canon)],
            "managed_by": managers,
            "source_ref": node.get("source_ref"),
            "related": sorted(set(related)),
        })
    return {"query": query, "found": True, "count": len(hits), "results": out}


# ── ③ impact ─────────────────────────────────────────────────────────────────

def impact(query, path=None):
    """What changing X touches: one hop along the edges, as a list to look at
    rather than a judgement.

    One hop is deliberate — two hops reaches nearly the whole graph, which
    carries no information.
    """
    index = _index(path)
    graph = load(path)
    hits = _match(query, path)
    if not hits:
        return {"query": query, "found": False}
    node = hits[0]
    out = {"query": query, "found": True, "subject": node["id"],
           "declaration_source": node.get("source_ref"),
           "same_axis": [], "canon_to_update": [], "managed_by": [],
           # These two stay out of depends_on_me because they ask for different work:
           #   constrained_by — whose criteria a change must satisfy first
           #   described_by   — whose derived artifacts must be recompiled after
           "constrained_by": [], "described_by": [],
           "depends_on_me": [], "i_depend_on": []}
    axis = None
    for edge in graph["edges"]:
        if edge["from"] == node["id"] and edge["rel"] in ("belongs_to", "serves") \
                and edge["to"].startswith("axis."):
            axis = edge["to"]
    for edge in graph["edges"]:
        if edge["to"] == node["id"]:
            if edge["rel"] == "canon_of":
                out["canon_to_update"].append(
                    {"id": edge["from"], "file": (index.get(edge["from"]) or {}).get("source_ref")})
            elif edge["rel"] == "manages":
                out["managed_by"].append(edge["from"])
            elif edge["rel"] == "constrains":
                out["constrained_by"].append(
                    {"id": edge["from"], "file": (index.get(edge["from"]) or {}).get("source_ref")})
            elif edge["rel"] == "describes":
                out["described_by"].append(
                    {"id": edge["from"], "file": (index.get(edge["from"]) or {}).get("source_ref")})
            else:
                out["depends_on_me"].append({"id": edge["from"], "rel": edge["rel"]})
        if edge["from"] == node["id"] and edge["to"] != axis:
            out["i_depend_on"].append({"id": edge["to"], "rel": edge["rel"]})
        if axis and edge["to"] == axis and edge["from"] != node["id"] \
                and edge["rel"] in ("belongs_to", "serves"):
            out["same_axis"].append(edge["from"])
    out["axis"] = axis
    for key in ("same_axis", "managed_by"):
        out[key] = sorted(set(out[key]))
    return out
