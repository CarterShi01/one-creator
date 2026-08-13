#!/usr/bin/env python3
"""Constructive disproof of the WorkItem data interface.

    python3 workitem/workitem-ops/selftest_model.py

For every schema constraint, construct a violation and assert `WorkItem.check()`
catches it. Running existing data through proves only that current data is legal,
never that a violation is rejected — a constraint lost in a migration stays green
until the first bad row is written.

stdlib only: instances are built and checked in memory, with no `oc.db`, no
`jsonschema` and no bound store, because the contract lives in the declaration
layer.
"""
import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from workitem.model import WorkItem                                   # noqa: E402

OK = []
REF = "workitem://oc/wi_000000000000000000000000000000aa"


def chk(label, cond, got=None):
    print(("  ✓ " if cond else "  ✗ ") + label + ("" if cond else "\n      got: %r" % (got,)))
    OK.append(bool(cond))


def base():
    """A legal manifest; every disproof starts here and changes exactly one thing."""
    return {
        "ref": REF,
        "schema_version": 1,
        "id": "wi_000000000000000000000000000000aa",
        "project_ref": "project://oc",
        "title": "打样",
        "objective": "验证声明层能不能把 schema 全部说出来。",
        "goal_refs": ["goal://first-3-users"],
        "success_criteria": ["每条 schema 约束都有一个反证"],
        "constraints": [],
        "ask": None,
        "ledger": [],
        "labels": {"kind": "feature", "intent": "build", "source": "founder",
                   "impact": "medium", "urgency": "normal", "risk": "low",
                   "horizon": "this-week", "tags": ["oc"]},
        "context": {"root_ref": "work://oc/wi_000000000000000000000000000000aa-daying",
                    "revision": None},
        "execution_policy": {"coordinator_role_ref": None, "required_role_refs": [],
                             "allowed_role_refs": [], "preferred_hand_refs": [],
                             "allowed_hand_refs": [], "workflow_ref": None},
        "runtime": {"board_ref": ("kanban://oc/"
                                   "wi_000000000000000000000000000000aa-daying"),
                    "root_card_ref": None, "binding_state": "pending", "last_error": None},
        "artifact_index_ref": None,
        "status": "active",
        "created_by_ref": "principal://founder",
        "planner_ref": None,
        "autonomy": None,
        "created_at": "2026-08-10T00:00:00.000Z",
        "updated_at": "2026-08-10T00:00:00.000Z",
        "revision": 1,
    }


def errors(**changes):
    """Errors after one change. Nested keys are written `a__b` (e.g. `labels__kind`)."""
    row = base()
    for key, value in changes.items():
        if "__" in key:
            outer, inner = key.split("__", 1)
            holder = dict(row.get(outer) or {})
            if value is _DELETE:
                holder.pop(inner, None)
            else:
                holder[inner] = value
            row[outer] = holder
        elif value is _DELETE:
            row.pop(key, None)
        else:
            row[key] = value
    return WorkItem._from_row(row).check()


class _Delete:
    def __repr__(self):
        return "<删掉这个键>"


_DELETE = _Delete()


def rejects(label, **changes):
    found = errors(**changes)
    chk(label, bool(found), found)


def accepts(label, **changes):
    found = errors(**changes)
    chk(label, not found, found)


# ── Reflected schema vs the hand-written one ─────────────────────────────────
#
# The disproofs prove every constraint is present; this proves none was added.
# Both directions are needed: one slip toward stricter silently rejects a batch
# of legal existing manifests, and that only surfaces in production.

_SCHEMA_KEYS = ("type", "enum", "pattern", "minLength", "maxLength", "minItems",
                "maxItems", "uniqueItems", "minimum", "maximum", "required",
                "additionalProperties")

# Where reflection is strictly stricter than the hand-written schema. Each entry
# needs a reason, and this table is where that reason lives.
KNOWN_TIGHTER = {
    # The hand-written schema says `format: date-time`, which jsonschema does not
    # check by default, so it blocks nothing. Both fields are server_managed, so
    # minLength catches exactly one more case: the server clock returning "".
    ("created_at", "minLength"), ("updated_at", "minLength"),
}


def _resolve(frag, defs):
    if "$ref" in frag:
        return _resolve(defs[frag["$ref"].split("/")[-1]], defs)
    if "oneOf" in frag:
        live = [b for b in (_resolve(x, defs) for x in frag["oneOf"])
                if b.get("type") != "null"]
        if len(live) == 1:
            return live[0]
        # Several non-null branches are one alternation. The declaration layer
        # says the same thing with a single regex; normalize both to one form so
        # the comparison is over accepted strings, not over JSON shape.
        return {"type": "string",
                "pattern": "^(?:%s)$" % "|".join("(?:%s)" % b["pattern"][1:-1] for b in live)}
    out = dict(frag)
    if "items" in out:
        out["items"] = _resolve(out["items"], defs)
    if "properties" in out:
        out["properties"] = {k: _resolve(v, defs) for k, v in out["properties"].items()}
    return out


def _norm(frag, defs):
    frag = _resolve(frag, defs)
    out = {k: frag[k] for k in _SCHEMA_KEYS if k in frag}
    if "const" in frag:
        out["enum"] = [frag["const"]]
    if "enum" in out:
        out.pop("type", None)                     # enum implies type; no diff
    if "items" in frag:
        out["items"] = _norm(frag["items"], defs)
    if "properties" in frag:
        out["properties"] = {k: _norm(v, defs) for k, v in frag["properties"].items()}
    return out


def schema_parity():
    print("── 反射出的 schema == workitem.schema.json(删它的前置)────────")
    from domain import schema as reflect                            # noqa: PLC0415
    path = os.path.join(REPO, "workitem", "core", "workitem.schema.json")
    with open(path, encoding="utf-8") as stream:
        hand = json.load(stream)
    defs = hand["$defs"]
    for name, spec in WorkItem.__fields__.items():
        mine = _norm(reflect.of_field(spec), defs)
        theirs = _norm(hand["properties"][name], defs)
        if mine == theirs:
            chk("⑱ %s 的 schema 逐条一致" % name, True)
            continue
        extra = sorted(k for k in set(mine) | set(theirs)
                       if mine.get(k) != theirs.get(k) and (name, k) not in KNOWN_TIGHTER)
        chk("⑱ %s 的 schema 只在已知加严处不同" % name, not extra,
            {k: (mine.get(k), theirs.get(k)) for k in extra})
    chk("⑲ 字段集合与手写 schema 的 properties 一致",
        set(WorkItem.__fields__) | {"ref"} == set(hand["properties"]) | {"ref"},
        sorted(set(WorkItem.__fields__) ^ set(hand["properties"])))
    chk("⑳ 手写 schema 的 required 全部是本类的必填字段",
        all(name in WorkItem.__fields__ for name in hand["required"]),
        [n for n in hand["required"] if n not in WorkItem.__fields__])


def main():
    print("── 基准必须是合法的(不然下面全部反证都无意义)──────────────")
    chk("① 合法 manifest 零错误", not errors(), errors())

    print("── 主键(typed ref,不是 slug)────────────────────────────")
    rejects("② 主键不是 workitem:// 形状要拒", ref="wi_abc")
    rejects("② 主键项目段非法要拒", ref="workitem://OC/wi_abc")
    accepts("② 合法主键放行", ref="workitem://oc-lab/wi_9f2a3b")

    print("── 标量字段的每条约束 ───────────────────────────────────")
    rejects("③ title 空要拒", title="")
    rejects("③ title 超 160 要拒", title="x" * 161)
    accepts("③ title 恰好 160 放行", title="x" * 160)
    rejects("④ objective 超 8000 要拒", objective="x" * 8001)
    rejects("⑤ id 不合 wi_ 形状要拒", id="abc")
    rejects("⑥ project_ref 不合形状要拒", project_ref="oc")
    rejects("⑦ created_by_ref 不合 principal|agent 要拒", created_by_ref="user://me")
    rejects("⑧ status 越出三态要拒", status="done")
    rejects("⑨ autonomy 越出两档要拒", autonomy="mode-c")
    rejects("⑩ revision < 1 要拒", revision=0)
    rejects("⑪ schema_version != 1 要拒", schema_version=2)
    rejects("⑫ planner_ref 不合 agent:// 要拒", planner_ref="principal://x")

    print("── 数组:上限 · 元素形状 · 唯一 · 非空 ─────────────────────")
    rejects("⑬ goal_refs 元素不合 goal:// 要拒", goal_refs=["first-3-users"])
    rejects("⑭ goal_refs 超 64 条要拒", goal_refs=["goal://g%d" % i for i in range(65)])
    rejects("⑮ goal_refs 重复要拒", goal_refs=["goal://a", "goal://a"])
    rejects("⑯ success_criteria 为空要拒(minItems 1)", success_criteria=[])
    rejects("⑰ success_criteria 元素超 2000 要拒", success_criteria=["x" * 2001])
    rejects("⑱ success_criteria 元素空串要拒", success_criteria=[""])
    rejects("⑲ constraints 超 64 条要拒", constraints=["c"] * 65)

    print("── labels:八个维度的闭集 + tags ──────────────────────────")
    for dimension, bad in (("kind", "chores"), ("intent", "ship"), ("source", "robot"),
                           ("impact", "huge"), ("urgency", "now"), ("risk", "unknown"),
                           ("horizon", "someday")):
        rejects("⑳ labels.%s 越出闭集要拒" % dimension, **{"labels__" + dimension: bad})
    rejects("㉑ labels 缺一个必填维度要拒", labels__tags=_DELETE)
    rejects("㉒ labels 多一个未声明的键要拒", labels__flavour="spicy")
    rejects("㉓ labels.tags 超 32 条要拒", labels__tags=["t%d" % i for i in range(33)])
    rejects("㉔ labels.tags 重复要拒", labels__tags=["a", "a"])
    rejects("㉕ labels.tags 元素不合 slug 要拒", labels__tags=["Not A Slug"])

    print("── 嵌套对象:context / execution_policy / runtime / ask ────")
    rejects("㉖ context 缺 revision 键要拒", context__revision=_DELETE)
    rejects("㉗ context.root_ref 形状非法要拒", context__root_ref="work://oc/nope")
    rejects("㉗ context.root_ref 拒绝 fresh cutover 前的 repo:// 形态",
            context__root_ref=("repo://oc/docs/work/"
                               "wi_000000000000000000000000000000aa-daying"))
    rejects("㉘ context 多一个键要拒", context__where="laptop")
    rejects("㉙ execution_policy 缺必填键要拒", execution_policy__workflow_ref=_DELETE)
    rejects("㉚ coordinator_role_ref 不合 agent:// 要拒",
            execution_policy__coordinator_role_ref="role://x")
    rejects("㉛ allowed_role_refs 超 128 条要拒",
            execution_policy__allowed_role_refs=["agent://r%d" % i for i in range(129)])
    accepts("㉛′ 规范化 tool_policy 合法", execution_policy={
        **base()["execution_policy"],
        "tool_policy": {"version": 1, "filesystem": "read-only",
                        "shell": False, "network": False,
                        "derived_from": {"autonomy": "mode-a", "risk": "high",
                                         "intent": "validate", "kind": "quality"}},
    })
    rejects("㉛″ tool_policy 越权到 danger-full-access 要拒", execution_policy={
        **base()["execution_policy"],
        "tool_policy": {"version": 1, "filesystem": "danger-full-access",
                        "shell": True, "network": True,
                        "derived_from": {"autonomy": "mode-a", "risk": "low",
                                         "intent": "build", "kind": "feature"}},
    })
    rejects("㉜ runtime.board_ref 形状非法要拒", runtime__board_ref="wi_abc")
    rejects("㉝ runtime.binding_state 越出三态要拒", runtime__binding_state="binding")
    rejects("㉞ runtime.last_error 超 500 要拒", runtime__last_error="x" * 501)
    rejects("㉟ ask 多一个未声明的键要拒", ask={"verbatim": "原话", "mood": "急"})
    rejects("㊱ ask.premises 元素空串要拒", ask={"premises": [""]})
    accepts("㊲ ask 缺席合法(没跑 /ask 直接 /do)", ask=None)

    print("── ledger:元素形状 + 上限 ───────────────────────────────")
    good = {"ref": "success:0", "verdict": "met", "one_line": "做到了",
            "evidence_ref": None, "card_ref": None, "acked": False, "at": "2026-08-10"}
    accepts("㊳ 一条合法台账放行", ledger=[good])
    rejects("㊴ 台账缺必填键要拒", ledger=[{k: v for k, v in good.items() if k != "at"}])
    rejects("㊵ 台账 verdict 越出闭集要拒", ledger=[{**good, "verdict": "maybe"}])
    rejects("㊶ 台账 ref 形状非法要拒", ledger=[{**good, "ref": "success"}])
    rejects("㊷ 台账 one_line 超 600 要拒", ledger=[{**good, "one_line": "x" * 601}])
    rejects("㊸ 台账 card_ref 不合 kanban://<板>/<卡> 要拒",
            ledger=[{**good, "card_ref": "kanban://board"}])
    rejects("㊹ 台账超 512 条要拒", ledger=[good] * 513)
    rejects("㊺ 台账多一个未声明的键要拒", ledger=[{**good, "note": "x"}])

    print("── 不变量:schema 说不出来的跨字段规则 ─────────────────────")
    rejects("㊻ 台账 ref 越界(指向不存在的判据)要拒",
            ledger=[{**good, "ref": "success:9"}])
    rejects("㊼ 台账 ref 前缀未知要拒", ledger=[{**good, "ref": "bogus:0"}])
    rejects("㊽ verdict=new 但 ref 不是 new 要拒",
            ledger=[{**good, "verdict": "new"}])
    rejects("㊾ ref=new 但 verdict 不是 new 要拒", ledger=[{**good, "ref": "new"}])
    rejects("㊿ ack 一条非 broken 要拒", ledger=[{**good, "acked": True}])
    accepts("㊿ ack 一条 broken 放行",
            ledger=[{**good, "verdict": "broken", "acked": True}])

    rejects("① ask.not_this 复述 success_criteria 要拒",
            ask={"not_this": ["每条 schema 约束都有一个反证"]})

    rejects("② required_role_refs 不是 allowed 的子集要拒",
            execution_policy={**base()["execution_policy"],
                              "required_role_refs": ["agent://a"],
                              "allowed_role_refs": ["agent://b"]})
    rejects("③ coordinator 不在 allowed 里要拒",
            execution_policy={**base()["execution_policy"],
                              "coordinator_role_ref": "agent://a",
                              "allowed_role_refs": ["agent://b"]})
    rejects("④ preferred_hand 不是 allowed_hand 的子集要拒",
            execution_policy={**base()["execution_policy"],
                              "preferred_hand_refs": ["hand://a"],
                              "allowed_hand_refs": ["hand://b"]})

    rejects("⑤ context.root_ref 不属于本项目要拒",
            context__root_ref="work://other/wi_000000000000000000000000000000aa-daying")
    rejects("⑥ artifact_index_ref 不属于本项目要拒",
            artifact_index_ref="repo://other/index.yaml")
    rejects("⑦ artifact_index_ref 路径穿越要拒",
            artifact_index_ref="repo://oc/../../etc/passwd")

    rejects("⑧ pending 却带着 root_card_ref 要拒",
            runtime={**base()["runtime"],
                     "root_card_ref": ("kanban://oc/"
                                       "wi_000000000000000000000000000000aa-daying/c1")})
    rejects("⑨ bound 却没有 root_card_ref 要拒",
            runtime={**base()["runtime"], "binding_state": "bound"})
    rejects("⑩ bound 却留着 last_error 要拒",
            runtime={**base()["runtime"], "binding_state": "bound",
                     "root_card_ref": ("kanban://oc/"
                                       "wi_000000000000000000000000000000aa-daying/c1"),
                     "last_error": "旧的失败"})
    rejects("⑪ failed 却没有 last_error 要拒",
            runtime={**base()["runtime"], "binding_state": "failed"})
    rejects("⑫ root_card_ref 不属于 board_ref 要拒",
            runtime={**base()["runtime"], "binding_state": "bound",
                     "root_card_ref": ("kanban://oc/"
                                       "wi_000000000000000000000000000000aa-other/c1")})

    rejects("⑫ Context unit 不属于本 WorkItem id 要拒",
            context={"root_ref": "work://oc/wi_other-daying", "revision": None},
            runtime={**base()["runtime"], "board_ref": "kanban://oc/wi_other-daying"})
    rejects("⑫ Artifact Index 不在同一 Work Unit 要拒",
            artifact_index_ref="work://oc/wi_other-daying/artifact-index.yaml")
    rejects("⑫ Artifact Index 文件名非规范值要拒",
            artifact_index_ref=("work://oc/wi_000000000000000000000000000000aa-daying/"
                                "index.yaml"))

    rejects("⑬ accepted 却没绑 root Card 要拒", status="accepted")
    rejects("⑭ accepted 却没有 artifact_index_ref 要拒",
            status="accepted",
            runtime={**base()["runtime"], "binding_state": "bound",
                     "root_card_ref": ("kanban://oc/"
                                       "wi_000000000000000000000000000000aa-daying/c1")})
    accepts("⑮ 齐全的 accepted 放行",
            status="accepted",
            artifact_index_ref=("work://oc/wi_000000000000000000000000000000aa-daying/"
                                "artifact-index.yaml"),
            runtime={**base()["runtime"], "binding_state": "bound",
                     "root_card_ref": ("kanban://oc/"
                                       "wi_000000000000000000000000000000aa-daying/c1")})

    print("── 必填字段缺席 ─────────────────────────────────────────")
    for name in ("project_ref", "title", "objective", "labels", "context",
                 "execution_policy", "runtime", "status", "created_by_ref",
                 "created_at", "updated_at", "revision"):
        rejects("⑯ 缺必填字段 %s 要拒" % name, **{name: _DELETE})
    for name in ("ask", "artifact_index_ref", "planner_ref", "autonomy"):
        accepts("⑰ 可选字段 %s 缺席放行" % name, **{name: _DELETE})

    schema_parity()

    print("\nworkitem model selftest: %d 过 · %d 败" % (sum(OK), len(OK) - sum(OK)))
    return all(OK)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
