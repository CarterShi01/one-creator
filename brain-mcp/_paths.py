"""brain-mcp · _paths — 导入引导:把所有子目录加进 sys.path,使扁平 `import X` 在重构后仍解析。
沿用 team/materialize 的 sys.path-flat 模式(零 import 重写)。server.py + 每个 selftest 先 `import _paths`。

只管**包内**;伸到 brain-mcp 之外(infra/ · team/)的惰性挂载在 `_repo.py`。

## ★ 2026-08-08:从**硬编码清单**改成**自动遍历**

改造前这里是一份手写的目录列表(`"gate", "intent/serve", "native/kanban", …`)。
那让本模块的核心承诺变成假的:

> "目录结构可以随架构演进重排,而不产生一次 import 大改"

—— 只有在**有人记得同步改这份清单**时才成立。而清单在文件里、纪律在注释里,
这正是本仓反复吃过亏的形状(见 `verification-plane.md` §2 那条被自己违反的纪律)。

自动遍历之后,**移动目录真的不需要改任何东西**,承诺第一次成为结构性质。

## 两条边界

- **排除 `tests/`**:测试不该被生产代码 import;它进 path 只会让模块名空间无谓变大。
- **排除以 `_`/`.` 开头的目录**(`__pycache__` · `.venv` 等)。
- 遍历顺序**排序后固定**:`sys.path` 的先后决定同名模块谁赢,不排序会让
  "在我机器上是好的"变成真的(不同文件系统的 `os.walk` 顺序不同)。

⚠️ **文件名仍须全局唯一** —— 这是扁平导入的代价,没有变。新建文件请带域前缀
(`work_store.py` 而不是 `store.py`),见 `docs/design/brain-mcp-architecture.md` §3。
"""
import os
import sys

_ROOT = os.path.dirname(os.path.abspath(__file__))
_SKIP = {"tests"}


def _subdirs(root):
    """root 及其全部子目录(排序、去掉不该进 path 的)。"""
    found = [root]
    for dirpath, dirnames, _ in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames
                             if not d.startswith((".", "_")) and d not in _SKIP)
        found += [os.path.join(dirpath, d) for d in dirnames]
    return found


for _p in _subdirs(_ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)
