"""系统全景模型的**唯一读门** —— 三个查询动词。

    map()        「这个系统由什么组成」   → 六轴 + 每轴的公民/模块/canon
    locate(x)    「X 是什么、归哪根轴、canon 在哪、谁管、代码在哪」
    impact(x)    「改 X 要动哪些地方」     → 沿边走出去的一跳邻居

`locate` 是 `/brain` 与座舱行动窗口的**第一落点**:认出来了就直接回答并转派,
认不出来才走原来的路。

## 只读,零写口(刻意的)

`architecture/` 是**只读模型**。要改系统,去改对应的声明源
(轴 → `core/axes.yaml`;公民 → `<citizen>/domain.yaml`;概念 → 语义卡;canon → 设计章)。
**一个能写的全景模型会立刻变成真相源,那就是母域** —— 本仓已犯过三次同样的错。

同 `infra/api.py` · `context/api.py`:只读、零副作用、不碰运行态。
"""

import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
MODEL = os.path.join(HERE, ".gen", "system-model.v1.json")

_CACHE = {}


class ArchitectureModelError(RuntimeError):
    """模型读不出来。**不静默降级** —— 读不到全景就该响亮地说,不该假装系统很简单。"""


def load(path=None):
    """整张图。取不到就抛(同各域读门的 fail-loud 纪律)。"""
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

def map(path=None):          # noqa: A001 —— 门上的动词名,故意与 builtin 同名(api.map)
    """六轴全景:每根轴挂着哪些公民 / 模块 / canon / 概念。一屏看完。"""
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
    """把一句自然语言/路径/工具名匹配到节点。命中多个就全返回,由调用方裁。

    匹配顺序刻意从严到宽:精确 id → 别名 → 标题 → source_ref 路径 → 子串。
    **不做模糊打分** —— 猜错一个节点比说「没找到」更坏,后者会让人自己去查。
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
    """一次回答清 5 个问题:它是什么 · 归哪根轴 · canon 在哪 · 谁管 · 代码在哪。"""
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
            # canon_of 的方向是 canon → 被定义者,故这里看 to 端。
            if edge["to"] == node["id"] and edge["rel"] == "canon_of":
                canon.append(edge["from"])
            # 轴的 canon 记在节点 meta 上(轴是唯一自持事实的 kind)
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
    """改 X 要动哪些地方 —— 沿边走一跳,给出**该看的清单**,不替人判断。

    刻意只走一跳:两跳之后几乎连通全图,那等于没有信息。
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
           # 元层两栏刻意分开列(不混进 depends_on_me),因为它们要人做的事不同:
           #   constrained_by —— 改它**必须先满足**谁的判据(公民继承 domain 的基类)
           #   described_by   —— 改完**谁的派生物要重跑**(architecture 的图)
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
