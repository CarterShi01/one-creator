"""兼容 shim —— 真身已下沉到 `domain/atomic_file.py`(ADR 0103)。

## 为什么下沉

声明层的写机械件(跨进程锁 + 原子写)被 `domain/store.py` 需要,
而依赖方向必须是 **brain-mcp → domain → citizen**,永不反向。
留在 `brain-mcp/kernel/` 就会让 `domain/` 反向依赖 brain-mcp。

## 为什么留 shim 而不是改调用点

仓内有 4 处 `import atomic_file`(`kernel/oc_export.py` · `usecases/appliers.py` ·
`domains/project/projects_registry.py` + 2 个 selftest;
`domains/execution/kanban_export.py` 已随 Hermes kanban 退役,ADR 0112)。
shim 让它们**零改动**,且全仓**只有一处实现**。
七个公民全迁完后可删本 shim 并改那 5 处 —— 搬家不夹带重构。

## 为什么是 `sys.path.append` 而不是 `insert(0)`

**append 是承重的,不是随手写的。** 仓根下有 `project/` `team/` `infra/` 三个包
与 brain-mcp 的扁平模块**同名**(`domains/project/project.py` · `app/adapters/team.py` ·
`app/adapters/infra.py`)。brain-mcp 自己的路径由 `_paths.py` 插在位置 0,
所以只要仓根**追加在末尾**,那三个名字仍解析到 brain-mcp 的模块,既有行为逐字节不变;
`domain` / `goal` 无同名冲突,解析到仓根的包。

⚠️ 改成 `insert(0, REPO)` 会让 `import project` 静默换一个模块 —— 那是大面积隐性行为变更。

## 为什么经包导入而不是按路径加载

按路径加载(`_repo._public_api()` 那套)会得到**第二个模块对象**,于是
`_THREAD_LOCKS` 有两份 —— 进程内线程锁失效(只剩 flock 兜底)。
经包导入保证 brain-mcp 与 `domain.store` 共用同一份锁表。
"""
import os as _os
import sys as _sys

_REPO = _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
if _REPO not in _sys.path:
    _sys.path.append(_REPO)          # ★ append,不是 insert(0) —— 见上

from domain import atomic_file as _module   # noqa: E402

file_lock = _module.file_lock
write_text = _module.write_text
append_text = _module.append_text
update_json = _module.update_json

__all__ = ["file_lock", "write_text", "append_text", "update_json"]
