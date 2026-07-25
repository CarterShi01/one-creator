"""dumper · _bootstrap — 导入引导:只读地把本目录与各真相源的路径挂上 sys.path。

沿用 `brain-mcp/_paths.py` 与 team/materialize 的 sys.path-flat 模式(零 import 重写)。
**本模块不修改被引入的任何文件**——dumper 的只读纪律,见 README。

裸 host(无 hermes / docker)上各 `ensure_*` 只负责挂路径;真正的 import 由各 adapter
懒加载并允许抛错,交给 `snapshot.probe()` 兜成 `ok:false`。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)


def _add(*parts):
    p = os.path.join(*parts)
    if os.path.isdir(p) and p not in sys.path:
        sys.path.insert(0, p)
    return os.path.isdir(p)


# 本目录自身(flat import:whitelist / snapshot / adapters.*)
_add(HERE)
_add(HERE, "adapters")


def ensure_brain_mcp():
    """挂 brain-mcp 的扁平 import 路径(kanban_tools / team_tools / memory_tools / notebook_tools)。

    复用 brain-mcp 自己的 `_paths` 引导,不重复它的子目录清单——它变了这里自动跟随。
    """
    root = os.path.join(REPO, "brain-mcp")
    if not os.path.isdir(root):
        raise RuntimeError("brain-mcp 不在本仓库")
    _add(REPO, "brain-mcp")
    import _paths  # noqa: F401  brain-mcp 的引导,import 即生效
    return root


def ensure_usage():
    if not _add(REPO, "team", "team-ops", "usage"):
        raise RuntimeError("team/team-ops/usage 不存在")


def ensure_materialize_state():
    """挂 team/materialize/state 到 sys.path,供 apply.py 读 `oc_paths`(纯函数,只读路径解析,
    不碰 materialize 引擎的 model/compile 内部)。"""
    if not _add(REPO, "team", "materialize", "state"):
        raise RuntimeError("team/materialize/state 不存在")


def ensure_infra_ops():
    if not _add(REPO, "infra", "ops"):
        raise RuntimeError("infra/ops 不存在")


def system_yaml():
    return os.path.join(REPO, "infra", "system.yaml")
