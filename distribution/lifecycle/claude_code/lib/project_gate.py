#!/usr/bin/env python3
"""The session's project-boundary gate (PreToolUse).

The question: a session running in directory A — how is it kept to only claiming
A's cards?

The answer: this can only be enforced on the hand side, and blocking one entry
point is enough.

The OC App cannot tell two directories on the same machine apart — it sees the same
principal, the same hand token, the same MCP registration, which is per-machine
rather than per-project. The OC App can guarantee ownership (you only touch your
own cards), which is already hard, but it cannot guarantee the project boundary,
because that boundary is a hand-side cwd fact — and the only enforcement point on
the hand side is the PreToolUse hook.

Blocking three entry points is enough because a card id can only ever come from the
claim entry point: work_next / work_pending / work_changes are blocked, while
work_context / work_signal / work_alive read the board directly and the board only
ever received card ids from the entry points. The project boundary is held by
narrowing the entry, not by comparing at every step, so the cost stays constant:
three tools, one string comparison.

This is a mistake-prevention gate, not a security boundary. The hook runs on the
hand side, so a broken, modified, or non-Claude-Code client can still claim across
projects; the real security boundary is the OC App ownership gate. This must
stay in the code: the repo has already paid once for two layers each assuming the
other enforced something neither did. Nobody should mistake the project boundary
for a security boundary and depend on it.
"""
import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
sys.path.insert(0, os.path.normpath(os.path.join(_HERE, "..", "..", "policy")))

import oc_project  # noqa: E402  the anchor is the only criterion; never add a second

# The claim/inbox entry points. Exactly these three; see the module docstring.
GATED = ("work-execution/next-work", "work-execution/pending-work", "work-execution/work-changes")

MCP_PREFIX = "mcp__"


def tool_of(name):
    """`mcp__oc-app__work-execution__next-work` → capability ref."""
    text = str(name or "")
    if not text.startswith(MCP_PREFIX):
        return None
    rest = text[len(MCP_PREFIX):]
    return rest.split("__", 1)[1].replace("__", "/") if "__" in rest else None


def decide(tool_name, tool_input, cwd=None):
    """Returns `(action, payload)`:

        ("allow", None)             not this gate's business
        ("deny", reason)            cross-project, or no anchor
        ("inject", {"project": …})  no project was passed, so the anchor fills it in

    `inject` also fixes a latent problem: omitting `project` used to fall back to
    MCP roots, which is officially deprecated. Injecting the anchor here keeps the
    hand side off that deprecated path.
    """
    tool = tool_of(tool_name)
    if tool not in GATED:
        return ("allow", None)

    anchor = oc_project.oc_slug(cwd)
    if not anchor:
        # matches the other hooks' "no anchor means hard silence": a directory not
        # onboarded to OC must not be able to claim any card
        return ("deny",
                "这个目录没有 `.oc/project` 锚 —— 它不是一个接入 OC 的项目,不能领卡。"
                "要接入先在项目根跑 `oc-init`;只是想问问题的话直接说话,不必领卡。")

    asked = str((tool_input or {}).get("project") or "").strip()
    if not asked:
        return ("inject", {"project": anchor})
    if asked != anchor:
        return ("deny",
                f"这个会话绑在项目 `{anchor}`(由 `.oc/project` 锚决定),"
                f"但这次要的是 `{asked}` 的卡。**一个会话只消费它所在项目的卡** —— "
                f"要干 `{asked}` 的活,换到那个项目的目录再开会话。\n"
                f"(这是防误伤的闸,不是安全边界;跨用户的隔离在大脑侧。)")
    return ("allow", None)


def emit(action, payload):
    """The PreToolUse output protocol. Nothing is printed on allow, for zero noise."""
    if action == "deny":
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": payload,
        }}, ensure_ascii=False))
    elif action == "inject":
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "allow",
            "updatedInput": payload,
        }}, ensure_ascii=False))


def main():
    try:
        event = json.loads(sys.stdin.read() or "{}")
    except Exception:  # noqa: BLE001  an unparseable event allows; a broken gate must not lock a person out
        return 0
    tool_input = event.get("tool_input") or {}
    action, payload = decide(event.get("tool_name") or "", tool_input, event.get("cwd"))
    if action == "inject":
        payload = {**tool_input, **payload}
    emit(action, payload)
    return 0


if __name__ == "__main__":
    sys.exit(main())
