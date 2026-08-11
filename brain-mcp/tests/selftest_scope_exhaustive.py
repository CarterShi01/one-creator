"""brain-mcp · **穷举**归属闸:每一个意图工具都必须要么过闸、要么显式豁免(ADR 0091 W1-d)。

## 为什么是穷举,而不是挑几个测

0091 用**一条**横切规则换掉了 32 份面闭集。清单塌成一条的直接好处是:
**负例也从 32 类塌成 1 类,而 1 类可以穷举** ——

    A 的凭据,能不能碰到 B 的任何一行?

穷举的价值不在今天(今天我逐个看过了),在**将来**:有人加了一个新的意图工具、
忘了接闸,这条会当场红。而"忘了接闸"恰恰是这类漏洞的**唯一**产生方式 ——
没有人会故意写一个不判归属的工具,都是加的时候没想到。

## 清单从哪来:`persona.INTENTS`,**不手抄第二份**

工具清单只有一处真相(`kernel/boundary/persona.py::INTENTS`)。这里 import 它而不是复制一份,
所以"加了工具"和"这条测试知道有新工具"是同一个动作 —— 漏不掉。
(W2 拆掉面闭集之后,`INTENTS` 就是那份唯一清单,本测试的依据只会更硬。)

## 豁免必须写理由

`EXEMPT` 里每一条都带一句为什么它不碰"某个用户的行"。**豁免不是白名单,是举证**:
读的时候能判断这条豁免是否还成立,而不是看到一个名字就放过去。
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


# ── 豁免:不碰"某个用户的行"的工具,逐条写明理由 ──────────────────────────────
EXEMPT = {
    "team_surface": "声明期:路由契约由 roster/resources 决定,不分区(0091 §2「声明期的不分区」)。",
    "team_roster": "声明期:角色名册由 team/core/roster.yaml 声明,是共享真相,不按用户分区。",
    "team_resources": "声明期:资源候选来自 team/core/catalog.yaml,与 roster 同属声明层,不分区。",
    "team_draft_create": "声明期:team resource draft 是共享治理队列,目标是真相源 team/core/*,不按用户分区。",
    "team_draft_list": "声明期:列 team resource draft review queue,它是团队共享治理队列,不按用户分区。",
    "team_draft_get": "声明期:读单条 team resource draft,它是团队共享治理队列,不按用户分区。",
    "team_draft_decide": "声明期:审批 team resource draft,审批的是共享 team as-code 变更,不按用户分区。",
    "team_draft_apply": "声明期:apply 已审批 team resource draft,最终写共享 team as-code,不按用户分区。",
    "context_read": "座舱专用,且授权由**已认证的 Panel** 逐次委派 "
                    "(`allowed_project_refs`),闸在调用方不在这里 —— 见其 docstring。",
    "recall_notebook": "笔记是创始人私产、单一挂载,不是多用户资源;公网面另有 "
                       "founder-only 硬拒(ADR 0090)。多用户化时要回来补这条。",
}

# 认得出"这里有闸"的痕迹。宽松匹配是刻意的:闸可能直接调、也可能经 SCOPE/helper 转一手,
# 只要这个模块**引用了归属机制**就算过 —— 真正逐条验行为的是那几份专门的红绿例。
GATE = re.compile(r"SCOPE\.check|scope_visible|VIEWER\.|DISPATCH\.|can_see|_owned_by"
                  r"|home_for|filter_mine|owned_by|caller_ref|PC\.current")

TOOLS = sorted(PERSONA.INTENTS)
check(f"清单来自 persona.INTENTS(共 {len(TOOLS)} 个),不是本文件里手抄的",
      len(TOOLS) >= 20, len(TOOLS))

# ── 工具 → 实现文件 ──────────────────────────────────────────────────────────
_BRAIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _src_with_usecases(path):
    src = open(path, encoding="utf-8", errors="replace").read()
    for name in re.findall(r"^\s*import\s+([a-zA-Z_]\w*)\s*$", src, re.M):
        usecase = os.path.join(_BRAIN, "usecases", name + ".py")
        if os.path.isfile(usecase):
            src += "\n" + open(usecase, encoding="utf-8", errors="replace").read()
    return src


# ★ 2026-08-10(ADR 0103 · G5):**手写 `async def` 不再是唯一的实现形态。**
# 公民化之后一部分工具由 `citizen_reflect.register_tools(mcp, XManager, ...)`
# 从 Manager 类**反射**出来 —— brain-mcp 里根本没有那个 `def`,于是这道闸把
# `workitem_{create,update,accept,cancel}` 全报成"找不到实现"。
#
# 修法是让发现跟着**真实装配**走,而不是补一张豁免名单:
#   ① 手写:文件里有 `async def <tool>(`
#   ② 反射:文件里 `register_tools(mcp, <Manager>, ...)`,工具名问 `tool_specs()` 要
# 归属闸对②同样成立且**必须**成立 —— 它是横切的租户不变式,由注册方
# (如 `workitem_api._guard`)挂上,所以实现文件记的就是那个注册方。
_REGISTERS = re.compile(r"register_tools\(\s*\w+\s*,\s*(\w+)")


def _reflected_tools(src):
    """这个文件经反射注册了哪些工具 —— 问类,不数字面量。"""
    names = set()
    for cls_name in _REGISTERS.findall(src):
        module = re.search(rf"from\s+([\w.]+)\s+import\s+[^\n]*\b{cls_name}\b", src)
        module_name = module.group(1) if module else None
        if not module_name:
            # `project-intent` 是合法的一级公民目录名，却不是合法的 Python
            # import statement token；其边界使用常量 importlib 赋值。静态发现必须
            # 识别真实装配形态，不能把整个域列成豁免。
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
            # 不静默吞:发现机制自己坏了,比"少一个工具"更值得当场看见。
            print("WARN 反射发现失败 %s.%s: %s" % (module_name, cls_name, error))
    return names


impl = {}
for path in glob.glob(os.path.join(_BRAIN, "**", "*.py"), recursive=True):
    if os.sep + "tests" + os.sep in path:
        continue
    src = open(path, encoding="utf-8", errors="replace").read()
    reflected = _reflected_tools(src) if "register_tools(" in src else set()
    for tool in TOOLS:
        if re.search(rf"async def {re.escape(tool)}\(", src) or tool in reflected:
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

# ── 闸只有一处实现 ───────────────────────────────────────────────────────────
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
    # 自己拼 board-not-found 而不经 scope.py = 又抄了一份闸
    if 'error": "board-not-found"' in src or "error': 'board-not-found'" in src:
        others.append(os.path.relpath(path, _BRAIN))
check("★ 没有第二处自己拼 `board-not-found` 的地方(一条规则一处实现)",
      not others, others)

print(f"\nscope exhaustive selftest: {sum(_ok)} 过 · {len(_ok) - sum(_ok)} 败")
sys.exit(0 if all(_ok) else 1)
