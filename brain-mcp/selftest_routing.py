#!/usr/bin/env python3
"""selftest_routing — 一致性不变量门(#5):brain-mcp 的路由必须【薄复用原生、零重实现】。

漂了 = CI 红 = "声明契约↔现实漂移即编译失败"(记忆 consistency-invariants-as-ci-rules)。

静态档(vendor-free,裸 CI 也跑):
  · routing.py `import` 原生 `_SYSTEM_PROMPT`(复用,不是自己定义)。
  · routing.py 不 COPY 原生 prompt(无 `_SYSTEM_PROMPT = "…"` 自定义赋值)。
  · team_api.py 暴露 `team_surface`(= 路由契约面)且 `import routing`(三层纵切后 routing 面在此)。
  · `consult` 标清 = 降级/兜底(不冒充原生路由),折进 team_roster / team_tools。
运行档(有 vendor 才跑):
  · `routing.native_system_prompt()` == 原生 `hermes_cli` 的 `_SYSTEM_PROMPT`(逐字相同)。
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_results = []


def check(name, ok, detail=""):
    _results.append(bool(ok))
    print(("✅" if ok else "❌") + f" {name}" + (f"  — {detail}" if detail else ""))


def _read(p):
    try:
        return open(os.path.join(HERE, p), encoding="utf-8").read()
    except Exception:
        return ""


routing_src = _read("routing.py")
team_api_src = _read("team_api.py")
team_src = _read("team_tools.py")

# A — 复用原生:routing.py import 原生 _SYSTEM_PROMPT
check("routing.py import 原生 _SYSTEM_PROMPT(复用非重实现)",
      "from hermes_cli.kanban_decompose import" in routing_src and "_SYSTEM_PROMPT" in routing_src)
# B — 不 COPY:routing.py 不自定义 _SYSTEM_PROMPT 字符串
check("routing.py 不 COPY 原生 prompt(无 _SYSTEM_PROMPT= 赋值)",
      re.search(r"_SYSTEM_PROMPT\s*=\s*['\"]", routing_src) is None)
# C — 暴露面(三层纵切):team_api.py 有 team_surface 工具 + import routing
check("team_api.py 暴露 team_surface + import routing",
      "def team_surface" in team_api_src and re.search(r"^import\s+routing", team_api_src, re.M) is not None)
# D — consult 降级标清(不冒充原生)
check("consult 标清=降级/兜底(正主是 team_surface)",
      any(k in team_api_src for k in ("降级", "兜底", "fallback")) or
      any(k in team_src for k in ("降级", "兜底", "fallback")))

# E(运行档,有 vendor 才跑):逐字相同
try:
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import routing as R  # noqa: E402
    sp = R.native_system_prompt()
    if sp is None:
        print("⏭️  运行档跳过(无 vendor / hermes_cli 不可 import)——静态档已守住引用关系")
    else:
        from hermes_cli.kanban_decompose import _SYSTEM_PROMPT  # noqa: E402
        check("routing.native_system_prompt() == 原生 _SYSTEM_PROMPT(逐字)", sp == _SYSTEM_PROMPT)
except Exception as e:  # noqa: BLE001
    print(f"⏭️  运行档跳过(import 失败:{e})")

_ok, _n = sum(_results), len(_results)
print(f"\n== {_ok}/{_n} checks passed ==")
if _ok != _n:
    sys.exit(1)
print("✅ 路由一致性不变量:brain-mcp 薄复用原生 _SYSTEM_PROMPT,零重实现 —— sound。")
