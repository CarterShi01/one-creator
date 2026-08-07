"""brain-mcp · native/store/atomic_file —— 原子文件写 + 跨进程建议锁。

## 来历

这份实现从 `native/workitem/workitem_store.py` 提取 —— 那是全仓**唯一**做对了的文件写:
跨进程 flock + 进程内 RLock + `tempfile` → `fsync` → `os.replace`。
它本身要被 SQLite 替掉(ADR 0097 W2),但**它的正确性必须留下来**:仓里还有约 20 处裸截断写
(`registry/projects_registry.py::write()` 与 `intent/control/appliers.py`),
它们既不加锁也不原子,`ensure()` 那种读-改-写还会丢更新。

## 什么时候用它,什么时候不用

- **用**:任何仍以文件为真相源的写入(声明层物化、导出产物)。
- **不用**:已经进 `oc.db` 的实体 —— 那些的原子性归 SQLite 事务,再套一层文件锁是纯负担。

## ⚠️ flock 是建议锁

它只约束**也来拿这把锁**的进程。绕过 `atomic_file` 直接 `open(path,"w")` 的代码不受任何约束 ——
所以纪律是"写这类文件一律经本模块",而不是"有锁就安全了"。
"""
import contextlib
import os
import tempfile
import threading

_THREAD_LOCKS = {}
_THREAD_LOCKS_GUARD = threading.Lock()


def _thread_lock(path):
    with _THREAD_LOCKS_GUARD:
        return _THREAD_LOCKS.setdefault(os.path.abspath(path), threading.RLock())


@contextlib.contextmanager
def file_lock(path):
    """跨进程建议锁 + 进程内线程锁。`path` 是锁文件本身(通常是 `<dir>/.lock`)。"""
    local = _thread_lock(path)
    with local:
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(path, "a+b") as handle:
            handle.seek(0, os.SEEK_END)
            if handle.tell() == 0:
                handle.write(b"\0")
                handle.flush()
            handle.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
                try:
                    yield
                finally:
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def write_text(path, text, encoding="utf-8"):
    """原子写:临时文件 → fsync → `os.replace`。

    `os.replace` 在同一文件系统内是原子的 —— 读者要么看到旧内容、要么看到新内容,
    **永远看不到半截**。这正是裸 `open(path,"w")` 给不了的:那个先把文件截成 0 字节,
    崩在中间就留下一个空文件或半截文件。
    """
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".atomic-", dir=directory)
    try:
        with os.fdopen(descriptor, "w", encoding=encoding, newline="\n") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        temporary = None
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)


def append_text(path, text, encoding="utf-8"):
    """追加 + fsync。给 append-only 账本(records / usage)用。

    追加**不用** temp+rename:rename 会重写整个文件,而账本的价值恰恰在于
    "只增不改" —— 那样 git diff 里才只出现新增行。
    """
    directory = os.path.dirname(os.path.abspath(path))
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, "a", encoding=encoding, newline="\n") as stream:
        stream.write(text)
        stream.flush()
        os.fsync(stream.fileno())


def update_json(path, mutate, default=None):
    """读-改-写一个 JSON 文件,**全程持锁** —— 这是 `ensure()` 那类丢更新的解药。

    `mutate(doc) -> doc`;返回 None 表示不写。
    """
    import json
    lock = path + ".lock"
    with file_lock(lock):
        try:
            with open(path, encoding="utf-8") as stream:
                current = json.load(stream)
        except (OSError, ValueError):
            current = default if default is not None else {}
        updated = mutate(current)
        if updated is None:
            return current
        write_text(path, json.dumps(updated, ensure_ascii=False, indent=2) + "\n")
        return updated
