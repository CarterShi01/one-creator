#!/usr/bin/env python3
"""goal 公民对象化 —— **对等性证明 #1 与 #3**(ADR 0103 打样)。

    python3 brain-mcp/tests/selftest_goal_reflect.py

证明什么:反射出的 MCP 面与今天手写的那份**逐条相同**。
证明不齐就不许翻开关(G5),更不许开始第二个公民。

    #1 工具面零漂移 —— 名字 · inputSchema 键集 · 无 budget/status · area 是 enum
    #3 读面零漂移   —— templates 集合 · list 有序 · 5 个 URI 的 read() 输出

⚠️ 比的是**解析后的对象**不是字符串:JSON 键序与 indent 差异不该算失败。
"""
import hashlib
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_BRAIN = os.path.dirname(_HERE)
_REPO = os.path.dirname(_BRAIN)
sys.path.insert(0, _BRAIN)
import _paths  # noqa: F401,E402

import egress as W                       # noqa: E402
import reflect                           # noqa: E402

sys.path.append(_REPO)
from goal.manager import GoalManager, configure_ports    # noqa: E402

OK = []


def chk(label, cond, got=None):
    print(("  ✓ " if cond else "  ✗ ") + label + ("" if cond else "\n      got: %r" % (got,)))
    OK.append(bool(cond))


def _diff(label, expected, actual, limit=3):
    """结构化 diff —— 报第一处不同,不是甩一整坨。"""
    if expected == actual:
        return True
    if isinstance(expected, dict) and isinstance(actual, dict):
        for key in sorted(set(expected) | set(actual)):
            if expected.get(key) != actual.get(key):
                print("      ✗ %s[%r]\n        期望 %r\n        实得 %r"
                      % (label, key, str(expected.get(key))[:200], str(actual.get(key))[:200]))
                limit -= 1
                if limit <= 0:
                    break
    elif isinstance(expected, list) and isinstance(actual, list):
        if len(expected) != len(actual):
            print("      ✗ %s 长度 %d ≠ %d" % (label, len(expected), len(actual)))
        for i, (e, a) in enumerate(zip(expected, actual)):
            if e != a:
                print("      ✗ %s[%d]\n        期望 %r\n        实得 %r"
                      % (label, i, str(e)[:200], str(a)[:200]))
                limit -= 1
                if limit <= 0:
                    break
    return False


def main():
    # 反射器要拿 egress 裁剪器 —— 出境是 brain-mcp 的横切边界,声明层不自带第二份
    configure_ports(area_record=W.area_record, goal_record=W.goal_record)

    print("── #1 工具面零漂移 ──────────────────────────────────────────")

    tools = {t["name"]: t for t in reflect.tool_specs(GoalManager)}
    # `review` 是 @compile,也进工具面;写面只有两个
    writes = {n for n, f in GoalManager.methods(kind="write")}
    chk("① 写工具名集合 == {goal_upsert, area_upsert}",
        writes == {"goal_upsert", "area_upsert"}, sorted(writes))

    # 基准是 **G0 冻结的结构快照**,不是活的旧函数 —— 旧函数 G6 会被删,
    # 而这条断言必须在旧实现消失之后仍然守得住"面没漂"。
    with open(os.path.join(_HERE, "fixtures", "goal-surface-baseline.v1.json"),
              encoding="utf-8") as stream:
        BASELINE = json.load(stream)

    for name in ("goal_upsert", "area_upsert"):
        expected = set(BASELINE["tools"][name]["params_mcp"])
        reflected = set(tools[name]["inputSchema"]["properties"])
        chk("② %s 参数集与 G0 冻结基线一致" % name,
            reflected == expected, sorted(reflected ^ expected))

    for name in ("goal_upsert", "area_upsert"):
        props = tools[name]["inputSchema"]["properties"]
        forbidden = set(BASELINE["tools"][name]["forbidden"])
        chk("③ %s 的 schema 里没有 %s" % (name, "/".join(sorted(forbidden))),
            not (forbidden & set(props)), sorted(props))

    from goal.model import Area
    area_schema = tools["goal_upsert"]["inputSchema"]["properties"]["area"]
    chk("④ area 是 enum,值集 == Area.keys(status=active)",
        area_schema.get("enum") == sorted(Area.keys(status="active")),
        area_schema)

    for name in ("goal_upsert", "area_upsert"):
        props = tools[name]["inputSchema"]["properties"]
        chk("④b %s 带 approval 三元组" % name,
            {"approval_ref", "approval_choice", "approval_source"} <= set(props))

    print("── #3 读面零漂移 ────────────────────────────────────────────")

    # 基准是 G0 录下的**旧手写实现的真实输出**(fixture 里的 `legacy_surface`)。
    # G8 之后 `goal_resources.py` 已退化为对反射的委派,拿它当基准是自证,
    # 所以基准必须是冻结的那一份。
    legacy = BASELINE["legacy_surface"]
    legacy_templates = {t["uriTemplate"]: t for t in legacy["__templates__"]}
    new_templates = {t["uriTemplate"]: t for t in reflect.resource_templates(GoalManager)}
    chk("⑤ resource URI 集合与冻结基线相同(5 个)",
        set(legacy_templates) == set(new_templates),
        sorted(set(legacy_templates) ^ set(new_templates)))
    same = all(legacy_templates[u] == new_templates.get(u) for u in legacy_templates)
    if not same:
        for u in legacy_templates:
            _diff("templates[%s]" % u, legacy_templates[u], new_templates.get(u))
    chk("⑤b 每条 template 的元数据(name/title/mimeType/annotations)相同", same)

    # ── 内容断言:只在声明源自 G0 未变时跑 ──────────────────────────────
    # 创始人改 goal/core/*.yaml 是正常操作,不该让这条假红;
    # 但只要没改,它就是一条**逐字节**的真证明。
    fresh = all(
        hashlib.sha256(open(os.path.join(_REPO, "goal", "core", "%s.yaml" % name),
                            "rb").read()).hexdigest() == digest
        for name, digest in BASELINE["source_sha256"].items())

    if not fresh:
        print("  ⏭  goal/core/*.yaml 已变(创始人改过),跳过内容断言 —— 结构断言仍已全跑")
    else:
        for visibility in ("founder", "partner"):
            key = "__list_%s__" % ("founder" if visibility == "founder" else "scoped")
            expected = legacy[key]
            actual = reflect.resource_list(GoalManager, visibility=visibility)
            ok = expected == actual
            if not ok:
                _diff("list_(%s).resources" % visibility,
                      expected["resources"], actual["resources"])
            chk("⑥ resources/list 有序相同 · visibility=%s(%d 条)"
                % (visibility, len(expected["resources"])), ok)

        uris = [u for u in legacy if not u.startswith("__")]
        mismatched, text_mismatch = [], []
        for uri in sorted(uris):
            e_block = legacy[uri]["contents"][0]
            a_block = reflect.read_uri(GoalManager, uri,
                                       visibility="founder")["contents"][0]
            same_meta = ({k: v for k, v in e_block.items() if k != "text"}
                         == {k: v for k, v in a_block.items() if k != "text"})
            same_body = json.loads(e_block["text"]) == json.loads(a_block["text"])
            if not (same_meta and same_body):
                mismatched.append(uri)
                _diff("read(%s).body" % uri,
                      json.loads(e_block["text"]), json.loads(a_block["text"]))
            if e_block["text"] != a_block["text"]:
                text_mismatch.append(uri)
        chk("⑦ %d 个 URI 的 read() 输出与 G0 旧实现相同" % len(uris), not mismatched, mismatched)
        chk("⑦b read() 的 text 逐字节相同(indent/ensure_ascii 一致)",
            not text_mismatch, text_mismatch)

    # founder-only 闸:partner 读 goal://focus 必须 not-found
    try:
        reflect.read_uri(GoalManager, "goal://focus", visibility="partner")
        chk("⑧ partner 读 goal://focus 应 not-found", False)
    except reflect.ResourceNotFound:
        chk("⑧ partner 读 goal://focus 应 not-found", True)

    print("\ngoal reflect selftest: %d 过 · %d 败" % (sum(OK), len(OK) - sum(OK)))
    return all(OK)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
