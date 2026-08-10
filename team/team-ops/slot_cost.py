#!/usr/bin/env python3
"""C0 三个槽的常驻成本(ADR 0100 ③ · context-layers.md §2.1 · brief §5)。

**「OC 在每只手上的常驻成本」= 三个槽的字节和。这个数在槽被声明之前算不出来。**
槽声明住 `context/core/context-slots.yaml`(ADR 0101 自 execution/ 迁入;
2026-08-10 ADR 0105 · B-3 自 `context/domain.yaml` 搬来 —— 它原本住在会被生成器
覆盖的那个文件里)。本脚本只负责把它量出来。

★ **不设 CI 门**(创始人裁决 2026-08-08):可读出、可审计,但不拦每一次改 `CLAUDE.md`。
  故本脚本**恒返回 0**,除非声明本身缺失(那是声明缺陷,不是成本超标)。

★ 量不到的一律打 `N/A(原因)`,**不打 0**。0 和「没量到」在成本表里是两件相反的事,
  混在一起会让常驻成本看起来凭空变小 —— 这正是本仓反复吃过亏的静默默认。

用法:
  python3 context/context-ops/slot_cost.py            # 量本机这只手
  python3 context/context-ops/slot_cost.py --json     # 机读

⚠️ brief §0.3:开发机只能测**本机这只手**;每只手各测一次要在核心机跑(§9 交接 A)。
"""

import fnmatch
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CONTEXT_DIR = os.path.dirname(HERE)
REPO_ROOT = os.path.dirname(CONTEXT_DIR)
sys.path.insert(0, REPO_ROOT)

import yaml  # noqa: E402

_MANIFEST = os.path.join(REPO_ROOT, "context", "core", "context-slots.yaml")

# brief §5.3 的纪律:harness 已经在 payload 的 System Prompt 里投 gitStatus,
# slot.resident 再投一遍 = 白烧常驻预算,而今天没有任何东西在看这件事。
_REPO_STATE_MARKERS = ("git status", "gitStatus", "当前分支", "Current branch",
                       "最近 commit", "Recent commits", "git log")


def _slots():
    with open(_MANIFEST, encoding="utf-8") as stream:
        document = yaml.safe_load(stream) or {}
    return document.get("context_slots") or []


def _expand(spec):
    """`measure` 里一条声明 → 实际文件列表。支持 `$HOME` / `$HERMES_HOME` 与通配。"""
    text = os.path.expandvars(os.path.expanduser(spec))
    if "$" in text:                       # 环境变量没设 —— 不是 0,是量不到
        return None, "%s 未设" % spec.split("/")[0]
    if not os.path.isabs(text):
        text = os.path.join(REPO_ROOT, text)
    if any(ch in text for ch in "*?["):
        return sorted(glob.glob(text)), None
    return ([text] if os.path.exists(text) else []), None


def _skill_catalog_bytes(paths):
    """Skill 只算 `name` + `description`,**正文不加载** —— harness 对 Skill 就是这么做的。

    这不是估算取巧:它就是 C0 里真实占的那部分(context-layers.md §2.1 的槽 1),
    整篇算进去会把常驻成本报高一个数量级。
    """
    total, counted, unreadable = 0, 0, []
    for path in paths:
        try:
            with open(path, encoding="utf-8") as stream:
                text = stream.read()
        except OSError as exc:
            unreadable.append("%s(%s)" % (os.path.relpath(path, REPO_ROOT), exc.strerror or exc))
            continue
        block = re.match(r"^---\n(.*?)\n---", text, re.S)
        if not block:
            continue
        front = yaml.safe_load(block.group(1)) or {}
        piece = "%s\n%s" % (front.get("name") or "", front.get("description") or "")
        total += len(piece.encode("utf-8"))
        counted += 1
    return total, counted, unreadable


def _tool_catalog_bytes(paths):
    """MCP 工具只算**名字 + description**,不算源码。

    与 Skill 那半同理:进 payload 的是名录,不是正文。此前这里按文件大小算,
    把 `*_api.py` 的源码字节全算进了常驻成本 —— 报高一个数量级,而且方向是错的
    (改一行实现会让「常驻成本」跳,可它一个字节都没进 payload)。
    FastMCP 的 description 取自函数 docstring(`@mcp.tool()` 无 description= 参数)。
    """
    import ast                                     # noqa: PLC0415

    total, counted, unreadable = 0, 0, []
    for path in paths:
        try:
            with open(path, encoding="utf-8") as stream:
                tree = ast.parse(stream.read(), filename=path)
        except (OSError, SyntaxError) as exc:
            unreadable.append("%s(%s)" % (os.path.relpath(path, REPO_ROOT), exc))
            continue
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            decorated = any("mcp.tool" in ast.unparse(d) for d in node.decorator_list)
            if not decorated:
                continue
            doc = ast.get_docstring(node) or ""
            total += len(("%s\n%s" % (node.name, doc)).encode("utf-8"))
            counted += 1
    return total, counted, unreadable


def _plain_bytes(paths):
    total, counted, unreadable = 0, 0, []
    for path in paths:
        try:
            total += os.path.getsize(path)
            counted += 1
        except OSError as exc:
            unreadable.append("%s(%s)" % (path, exc.strerror or exc))
    return total, counted, unreadable


def _resident_discipline(paths):
    """§5.3:slot.resident 不得重复投 repo 状态。**warning 不阻塞。**"""
    hits = []
    for path in paths:
        try:
            with open(path, encoding="utf-8", errors="replace") as stream:
                text = stream.read()
        except OSError:
            continue
        for marker in _REPO_STATE_MARKERS:
            if marker in text:
                hits.append((os.path.relpath(path, REPO_ROOT) if path.startswith(REPO_ROOT)
                             else path, marker))
    return hits


def measure():
    out = []
    for slot in _slots():
        row = {"id": slot.get("id"), "filled_by": slot.get("filled_by"),
               "bytes": None, "files": 0, "unmeasured": [], "unreadable": []}
        specs = slot.get("measure") or []
        if not specs:
            row["unmeasured"].append("本槽无静态 measure 声明")
            out.append(row)
            continue
        paths, total = [], 0
        for spec in specs:
            found, reason = _expand(spec)
            if found is None:
                row["unmeasured"].append("%s → %s" % (spec, reason))
                continue
            if not found:
                row["unmeasured"].append("%s → 本机不存在" % spec)
                continue
            paths.extend(found)
        if not paths:
            out.append(row)
            continue
        # 三种量法,按「进 payload 的到底是什么」分,不按文件类型分:
        #   SKILL.md   → 只算 name + description(正文不加载)
        #   *_api.py   → 只算 @mcp.tool 的名字 + docstring(源码不进 payload)
        #   其余       → 全文进 payload,按文件大小算
        skills = [p for p in paths if fnmatch.fnmatch(os.path.basename(p), "SKILL.md")]
        tools = [p for p in paths if p not in skills and p.endswith("_api.py")]
        others = [p for p in paths if p not in skills and p not in tools]
        for chunk, fn in ((skills, _skill_catalog_bytes),
                          (tools, _tool_catalog_bytes),
                          (others, _plain_bytes)):
            if not chunk:
                continue
            size, count, bad = fn(chunk)
            total += size
            row["files"] += count
            row["unreadable"].extend(bad)
        row["bytes"] = total
        if row["id"] == "slot.resident":
            row["discipline"] = _resident_discipline(others)
        out.append(row)
    return out


def main():
    rows = measure()
    if not rows:
        print("✗ context/core/context-slots.yaml 没有 context_slots 声明 —— 成本无从算起")
        return 1
    if "--json" in sys.argv:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return 0

    print("C0 常驻成本(本机这只手;每只手各测一次要在核心机跑 —— brief §9 交接 A)")
    print("─" * 64)
    known, partial = 0, False
    for row in rows:
        if row["bytes"] is None:
            print("%-14s N/A          %s" % (row["id"], ";".join(row["unmeasured"])))
            partial = True
            continue
        note = "%d 个文件,%s 填" % (row["files"], row["filled_by"])
        print("%-14s %8d bytes  (%s)" % (row["id"], row["bytes"], note))
        known += row["bytes"]
        for item in row["unmeasured"]:
            print("%-14s   ⚠ 未计入:%s" % ("", item))
            partial = True
        for item in row["unreadable"]:
            print("%-14s   ⚠ 读不到:%s" % ("", item))
            partial = True
    print("─" * 64)
    print("%-14s %8d bytes%s" % ("OC 常驻成本", known, "  ★ 不完整,见上面的未计入项" if partial else ""))

    for row in rows:
        for path, marker in row.get("discipline") or []:
            print("\n⚠ warning(§5.3,不阻塞):%s 含 %r —— harness 已在 payload 里投 gitStatus,"
                  "重复投等于白烧常驻预算" % (path, marker))
    return 0


if __name__ == "__main__":
    sys.exit(main())
