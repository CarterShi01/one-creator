"""brain-mcp · an **exhaustive** ownership gate: every intent tool must
either pass through the ownership gate or be explicitly exempted.

## Why exhaustive, rather than testing a sample

A single cross-cutting rule replaced 32 separate per-surface closed
sets. The direct benefit of collapsing that list into one rule is that
**the negative-test space also collapses from 32 categories into 1, and
1 category can be exhaustively enumerated**:

    Can A's credentials touch any of B's rows?

The value of exhaustiveness isn't today (today, every tool has been
checked by hand); it's **in the future**: when someone adds a new
intent tool and forgets to wire it into the gate, this test goes red on
the spot. "Forgot to wire the gate in" is the **only** way this class
of vulnerability is ever introduced -- nobody deliberately writes a
tool that skips an ownership check, it just never occurs to them while
adding one.

## Where the tool list comes from: `persona.INTENTS`, never a hand-copied second list

The tool list has exactly one source of truth
(`kernel/boundary/persona.py::INTENTS`). This test imports it instead of
duplicating it, so "a tool was added" and "this test knows about the
new tool" are the same action -- nothing can slip through. (Once the
per-surface closed sets were dismantled, `INTENTS` became the single
authoritative list, which only makes this test's foundation more
solid.)

## Every exemption must state its reason

Every entry in `EXEMPT` carries a sentence explaining why it never
touches "some specific user's row." **An exemption is not a whitelist,
it's a burden of proof**: a reader must be able to judge whether the
exemption still holds, not wave it through just because a name matches.
"""
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _paths  # noqa: F401,E402

import citizen_reflect as reflect  # noqa: E402
import persona as PERSONA  # noqa: E402

_ok = []


def check(desc, cond, got=None):
    _ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + desc + ("" if cond or got is None else f" — {got!r}"))


# -- exemptions: tools that never touch "some specific user's row," each with its reason --
EXEMPT = {
    "team_surface": "声明期:路由契约由 roster/resources 决定,不分区(0091 §2「声明期的不分区」)。",
    "team_roster": "声明期:角色名册由 team/core/roster.yaml 声明,是共享真相,不按用户分区。",
    "team_resources": "声明期:资源候选来自 team/core/catalog.yaml,与 roster 同属声明层,不分区。",
    "team_draft_create": "声明期:team resource draft 是共享治理队列,目标是真相源 team/core/*,不按用户分区。",
    "team_draft_list": "声明期:列 team resource draft review queue,它是团队共享治理队列,不按用户分区。",
    "team_draft_get": "声明期:读单条 team resource draft,它是团队共享治理队列,不按用户分区。",
    "team_draft_decide": "声明期:审批 team resource draft,审批的是共享 team as-code 变更,不按用户分区。",
    "team_draft_apply": "声明期:apply 已审批 team resource draft,最终写共享 team as-code,不按用户分区。",
    "recall_notebook": "笔记是创始人私产、单一挂载,不是多用户资源;公网面另有 "
                       "founder-only 硬拒(ADR 0090)。多用户化时要回来补这条。",
}

# Recognizes evidence that "a gate is present here." The matching is
# deliberately loose: the gate might be called directly, or indirectly
# through SCOPE/a helper -- as long as this module **references the
# ownership mechanism at all**, it passes. The dedicated pass/fail
# suites elsewhere are what actually verify behavior line by line.
GATE = re.compile(r"SCOPE\.check|scope_visible|VIEWER\.|DISPATCH\.|can_see|_owned_by"
                  r"|home_for|filter_mine|owned_by|caller_ref|PC\.current")

TOOLS = sorted(PERSONA.INTENTS)
check(f"清单来自 persona.INTENTS(共 {len(TOOLS)} 个),不是本文件里手抄的",
      len(TOOLS) >= 20, len(TOOLS))

# -- tool -> implementation file --
_BRAIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _src_with_usecases(path):
    src = open(path, encoding="utf-8", errors="replace").read()
    for name in re.findall(r"^\s*import\s+([a-zA-Z_]\w*)\s*$", src, re.M):
        usecase = os.path.join(_BRAIN, "usecases", name + ".py")
        if os.path.isfile(usecase):
            src += "\n" + open(usecase, encoding="utf-8", errors="replace").read()
    return src


# **Hand-written `async def` is no longer the only implementation
# shape.** After citizen-ification, some tools are **reflected** off a
# Manager class via `citizen_reflect.register_tools(mcp, XManager,
# ...)` -- there's no matching `def` anywhere in brain-mcp for those, so
# this gate was reporting `workitem_{create,update,accept,cancel}` as
# entirely missing an implementation.
#
# The fix is to make discovery follow **real wiring** rather than
# patching in an exemption list:
#   1. hand-written: the file contains `async def <tool>(`
#   2. reflected: the file contains `register_tools(mcp, <Manager>,
#      ...)`, and the tool name is looked up via `tool_specs()`
# The ownership gate applies equally, and **must** apply, to case 2 --
# it's a cross-cutting tenancy invariant hung on by the registrar (e.g.
# `workitem_api._guard`), so the implementation file recorded is that
# registrar's file.
_REGISTERS = re.compile(r"register_tools\(\s*\w+\s*,\s*(\w+)")


def _reflected_tools(src):
    """Which tools this file registers via reflection -- asks the class, doesn't hardcode literals."""
    names = set()
    for cls_name in _REGISTERS.findall(src):
        module = re.search(rf"from\s+([\w.]+)\s+import\s+[^\n]*\b{cls_name}\b", src)
        module_name = module.group(1) if module else None
        if not module_name:
            # `project-intent` is a valid first-class-citizen
            # directory name, but not a valid Python import statement
            # token; its boundary uses a constant importlib assignment
            # instead. Static discovery has to recognize this real
            # wiring shape rather than exempting the whole domain
            # outright.
            dynamic = re.search(
                rf"{cls_name}\s*=\s*importlib\.import_module\(\s*"
                rf"[\"']([^\"']+)[\"']\s*\)\.{cls_name}", src, re.S)
            module_name = dynamic.group(1) if dynamic else None
        if not module_name:
            continue
        try:
            import importlib
            cls = getattr(importlib.import_module(module_name), cls_name)
            names |= {spec["name"] for spec in reflect.tool_specs(cls)}
        except Exception as error:              # noqa: BLE001
            # never swallow silently: the discovery mechanism itself breaking is more worth seeing immediately than "one tool missing" would be.
            print("WARN 反射发现失败 %s.%s: %s" % (module_name, cls_name, error))
    return names


def _explicit_factory_tools(src):
    """Discover typed tools returned by an explicit local factory.

    Project Intent transitions share one typed closure so their signatures and
    approval envelope cannot drift.  They are not reflector registrations, but
    they still have concrete ``mcp.tool()(transition(name))`` registrations.
    """
    if "def transition(" not in src or "mcp.tool()(transition(" not in src:
        return set()
    return set(re.findall(r'"(project_intent_(?:accept|reject|archive|supersede))"', src))


impl = {}
for path in glob.glob(os.path.join(_BRAIN, "**", "*.py"), recursive=True):
    if os.sep + "tests" + os.sep in path:
        continue
    src = open(path, encoding="utf-8", errors="replace").read()
    reflected = _reflected_tools(src) if "register_tools(" in src else set()
    factory_tools = _explicit_factory_tools(src)
    for tool in TOOLS:
        if (re.search(rf"async def {re.escape(tool)}\(", src)
                or tool in reflected or tool in factory_tools):
            impl.setdefault(tool, []).append(path)

ungated, unknown = [], []
for tool in TOOLS:
    if tool in EXEMPT:
        continue
    files = impl.get(tool) or []
    if not files:
        unknown.append(tool)
        continue
    if not any(GATE.search(_src_with_usecases(f)) for f in files):
        ungated.append((tool, os.path.relpath(files[0], _BRAIN)))

check("★ **每个非豁免工具都过归属闸** —— 加了新工具忘接闸,这条会当场红",
      not ungated, ungated)
check("每个非豁免工具都找得到实现(找不到 = 清单与代码漂了)", not unknown, unknown)
check("豁免条目都还在清单里(清单删了工具,豁免要跟着删)",
      not (set(EXEMPT) - set(TOOLS)), sorted(set(EXEMPT) - set(TOOLS)))
check("每条豁免都写了理由,且理由不是空话",
      all(len(v) > 20 for v in EXEMPT.values()),
      [k for k, v in EXEMPT.items() if len(v) <= 20])

# -- the gate has exactly one implementation --
scope_path = next((os.path.join(r, "scope.py") for r, _d, fs in os.walk(_BRAIN)
                   if "scope.py" in fs), "")
scope_src = open(scope_path, encoding="utf-8").read() if scope_path else ""
check("闸的实现在 `kernel/boundary/scope.py`,且它自己就调 VIEWER + can_see",
      "VIEWER.resolve" in scope_src and "can_see" in scope_src)

others = []
for path in glob.glob(os.path.join(_BRAIN, "**", "*.py"), recursive=True):
    if path == scope_path or os.sep + "tests" + os.sep in path:
        continue
    src = open(path, encoding="utf-8", errors="replace").read()
    # hand-assembling a board-not-found response instead of going through scope.py would mean re-implementing the gate a second time
    if 'error": "board-not-found"' in src or "error': 'board-not-found'" in src:
        others.append(os.path.relpath(path, _BRAIN))
check("★ 没有第二处自己拼 `board-not-found` 的地方(一条规则一处实现)",
      not others, others)

print(f"\nscope exhaustive selftest: {sum(_ok)} 过 · {len(_ok) - sum(_ok)} 败")
sys.exit(0 if all(_ok) else 1)
