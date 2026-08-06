"""brain-mcp · _paths — 导入引导:把所有子目录加进 sys.path,使扁平 `import X` 在重构后仍解析。
沿用 team/materialize 的 sys.path-flat 模式(零 import 重写)。server.py + 每个 selftest 先 `import _paths`。

只管**包内**;伸到 brain-mcp 之外(infra/ · team/)的惰性挂载在 `_repo.py`。
"""
import os
import sys

_ROOT = os.path.dirname(os.path.abspath(__file__))
for _sub in ("", "gate", "intent/serve", "intent/control", "intent/cockpit", "intent/consult",
             "tenancy",
             "native", "native/kanban", "native/team", "native/memory", "native/notebook", "native/resources",
             "native/records", "native/context", "native/workitem", "native/sessions",
             "native/store",
             "native/gateway",
             "native/cron",
             "projection", "projection/adapters",
             "bridge/dispatch", "bridge/sourcing", "bridge/housekeeping", "registry", "serve"):
    _p = os.path.join(_ROOT, _sub)
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)
