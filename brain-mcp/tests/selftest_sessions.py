"""brain-mcp · pass/fail cases for the Cockpit L2 session index.

Guards three boundaries, not just "the functions run":
  1. owner isolation -- fetching someone else's session and fetching one that doesn't exist both
     return the same not_found, so existence is never leaked.
  2. answer bodies are never stored -- only the index plus each round's original question text.
  3. anchor is a closed set -- an out-of-range or traversal value is rejected outright, never
     silently dropped (dropping it would leave behind an orphaned session with nothing to hang off
     of).
"""
import os
import sys
import tempfile
import shutil

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _paths  # noqa: F401,E402

_TMP = tempfile.mkdtemp(prefix="oc-sess-selftest-")
os.environ["OC_SESSIONS_DB"] = os.path.join(_TMP, "oc.db")   # the source of truth moved to oc.db

import oc_store as OC  # noqa: E402
import session_tools as S  # noqa: E402

OC.reset_init_cache()

_ok = []


def check(desc, cond, got=None):
    _ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + desc + ("" if cond or got is None else f" — {got!r}"))


def module_file(name):
    filename = name + ".py"
    brain = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for dirpath, dirnames, filenames in os.walk(brain):
        dirnames[:] = [d for d in dirnames if d != "__pycache__"]
        if filename in filenames:
            return os.path.join(dirpath, filename)
    raise FileNotFoundError(filename)


try:
    anchored = S.create("founder:me", "panel",
                        {"kind": "project", "slug": "monge-ai", "label": "Monge AI"})["session"]
    S.create("founder:me")
    other = S.create("partner:bob")["session"]

    # 1. owner isolation
    check("owner 隔离:me 只看到自己的 2 条", len(S.list_("founder:me")["sessions"]) == 2)
    check("owner 隔离:bob 只看到自己的 1 条", len(S.list_("partner:bob")["sessions"]) == 1)
    check("取别人的会话 → not_found(与不存在同貌,不泄漏存在性)",
          S.get("founder:me", other["id"]) == {"ok": False, "error": "not_found"})
    check("删不掉别人的会话", S.remove("founder:me", other["id"])["ok"] is False)

    # 3. anchor closed set
    check("anchor kind 越闭集 → 拒绝(不静默丢)",
          S.create("x", "panel", {"kind": "banana", "slug": "z"})["ok"] is False)
    check("anchor slug 路径穿越 → 拒绝",
          S.create("x", "panel", {"kind": "project", "slug": "../../etc"})["ok"] is False)
    check("无 anchor 合法(未挂靠是一等状态)", S.create("x")["ok"] is True)

    S.append_turn("founder:me", anchored["id"], "这个项目下一步做什么?", "bot-1", "idea.appraise")
    S.append_turn("founder:me", anchored["id"], "第二问", "bot-2", "idea.appraise")
    detail = S.get("founder:me", anchored["id"])["session"]

    check("两轮都记下了", len(detail["turns"]) == 2)
    # 2. no body content stored -- the single most load-bearing assertion in this file
    check("★ 每轮只有 question + run_id,无答案正文",
          all(set(turn) <= {"question", "run_id", "flow_id", "at"} for turn in detail["turns"]))
    check("preview 取**首轮**(取末轮会让同一条会话不断改名,找不回来)",
          detail["preview"].startswith("这个项目下一步"))
    check("flow_ids 去重", detail["flow_ids"] == ["idea.appraise"])
    check("空 question 被拒", S.append_turn("founder:me", anchored["id"], "  ", "bot-3")["ok"] is False)
    check("往别人的会话里写 → not_found",
          S.append_turn("founder:me", other["id"], "x", "bot-9")["ok"] is False)

    groups = S.grouped("founder:me")["groups"]
    check("挂靠组在前", groups[0]["anchor"] and groups[0]["anchor"]["slug"] == "monge-ai")
    check("未挂靠组在最后(它是兜底不是主视图)", groups[-1]["anchor"] is None)

    import importlib
    importlib.reload(S)
    check("重新加载后历史还在(落盘生效)",
          len(S.get("founder:me", anchored["id"])["session"]["turns"]) == 2)
    check("删自己的生效", S.remove("founder:me", anchored["id"])["ok"] is True)

    # -- The MCP surface must never accept an `owner` parameter again -------------------
    #
    # This is a static assertion (it reads the source), not a behavioral one -- because what it's
    # guarding is exactly the class of bug a behavioral test can't catch: `owner` used to be a
    # caller-supplied argument that the private domain never validated, so passing someone else's
    # identifier as a string was enough to read or delete their session. A behavioral test would
    # always pass the "correct" value matching the signature and would never uncover this.
    #
    # The shape here is copied directly from `selftest_projection_board.py`: if the string shows up
    # anywhere in the file, this goes red.
    import re
    api_src = open(module_file("sessions_api"), encoding="utf-8").read()
    # Only scans actual definitions (a nested def indented exactly four spaces); the module
    # docstring quotes the old signature `async def session_xxx(owner: str, ...)` verbatim to
    # explain the history -- that's documentation, not code, and must not trip this check.
    sigs = re.findall(r"^    async def (session_\w+)\((.*?)\)\s*->", api_src, re.S | re.M)
    check("★ 五个会话工具都还在", len(sigs) == 5, [s[0] for s in sigs])
    offenders = [name for name, params in sigs if re.search(r"\bowner\s*:", params)]
    check("★ 没有任何一个会话工具再接受 `owner` 参数(结构性不可指定别人)",
          not offenders, offenders)
    check("★ owner 来自请求身份(源码里有 principal_ctx 的调用)",
          "PC.current()" in api_src and "import principal_ctx" in api_src)

    # The store layer's owner isolation still holds case by case (already verified above); this
    # just pins down once more that "doesn't exist" and "isn't yours" look identical.
    ghost = S.get("nobody-at-all", "sess-does-not-exist")
    stolen = S.get("nobody-at-all", other["id"])
    check("★ 不存在与不属于你返回**逐字相同**的错误(不给存在性 oracle)",
          ghost == stolen == {"ok": False, "error": "not_found"}, (ghost, stolen))
finally:
    shutil.rmtree(_TMP, ignore_errors=True)

print(f"\nsessions selftest: {sum(_ok)} 过 · {len(_ok) - sum(_ok)} 败")
sys.exit(0 if all(_ok) else 1)
