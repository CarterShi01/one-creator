#!/usr/bin/env python3
"""The resident cost of the three C0 slots.

OC's resident cost on each hand is the byte sum of the three slots, a number
uncomputable until the slots are declared. Slot declarations live in
`context/core/context-slots.yaml`. This script only measures it.

No CI gate: readable and auditable, but it does not block every CLAUDE.md edit.
So this script always exits 0, unless a declaration itself is missing — a
declaration defect, not a cost overrun.

Whatever cannot be measured is marked `N/A(reason)`, never 0. Those are opposite
things in a cost table, and conflating them makes resident cost look smaller than
it is — a silent default this repo has been burned by before.

Usage:
  python3 context/context-ops/slot_cost.py
  python3 context/context-ops/slot_cost.py --json

A dev machine can only measure the hand running on it; measuring every hand needs
the core machine.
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

# The harness already injects gitStatus into the system prompt; slot.resident
# injecting it again wastes resident budget for no reason, and nothing currently
# checks for that duplication.
_REPO_STATE_MARKERS = ("git status", "gitStatus", "当前分支", "Current branch",
                       "最近 commit", "Recent commits", "git log")


def _slots():
    with open(_MANIFEST, encoding="utf-8") as stream:
        document = yaml.safe_load(stream) or {}
    return document.get("context_slots") or []


def _expand(spec):
    """One declaration in `measure` → the actual list of files. Supports `$HOME` /
    `$HERMES_HOME` and globs."""
    text = os.path.expandvars(os.path.expanduser(spec))
    if "$" in text:                       # an unset environment variable is unmeasurable, not zero
        return None, "%s 未设" % spec.split("/")[0]
    if not os.path.isabs(text):
        text = os.path.join(REPO_ROOT, text)
    if any(ch in text for ch in "*?["):
        return sorted(glob.glob(text)), None
    return ([text] if os.path.exists(text) else []), None


def _skill_catalog_bytes(paths):
    """Only `name` + `description` count for a Skill, never the body — that is exactly
    how the harness treats a Skill.

    Not a shortcut estimate: this really is what occupies the resident slot, and
    counting the full body would report cost an order of magnitude too high.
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
    """Only name plus description count for an MCP tool, never source code.

    The same reasoning as Skill: what enters the payload is the directory listing,
    not the body. Counting by file size once made a one-line implementation change
    move "resident cost" while contributing zero bytes to the actual payload.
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
    """`slot.resident` must not duplicate repo status injection. A warning, not a block."""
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
        # Three measurement rules, split by what actually enters the payload, not by
        #   file type: SKILL.md counts only name + description, *_api.py counts only
        #   each @mcp.tool's name + docstring, everything else counts full file size.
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
