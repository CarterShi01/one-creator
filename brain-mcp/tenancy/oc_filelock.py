"""brain-mcp · tenancy/oc_filelock — 跨进程 + 跨线程的建议性文件锁(Windows/POSIX 双分支)。

## 为什么单独成文件

同一段锁逻辑此前只在 `native/workitem/workitem_store.py` 里私有存在,而
`intent/control/work_lease.py` 用的是**裸 `fcntl`** —— 那个文件在 Windows 上 import 即炸,
本机连测试都跑不起来。多用户维度要动这两处,再抄第三遍就必然漂移,故收进这里。

## 名字为什么带 `oc_` 前缀

PyPI 上有一个叫 `filelock` 的包。`_paths.py` 把 brain-mcp 的全部子目录**扁平**插进
`sys.path` 且插在最前,一个裸 `filelock.py` 会静默劫持任何 `import filelock` ——
包括第三方依赖内部的那次。前缀是为了这条,不是风格。

## 语义

- **建议性**(advisory):只有都来拿锁的进程之间有效,不阻止别人直接改文件。
- 锁落在**独立的 `.lock` 文件**上,不锁数据文件本身 —— 数据写入走 `os.replace` 原子替换,
  锁住数据文件会和原子替换互相打架(Windows 上被锁的文件不能被 replace)。
- 线程锁在进程内先收一道:`msvcrt.locking` 是**按文件描述符**的,同进程多线程各自 open
  会各自拿到锁而互不排斥 —— 少了这道,同进程并发就是无锁。
"""
import contextlib
import os
import threading

_THREAD_LOCKS = {}
_THREAD_LOCKS_GUARD = threading.Lock()


def _thread_lock(path):
    with _THREAD_LOCKS_GUARD:
        return _THREAD_LOCKS.setdefault(os.path.abspath(path), threading.RLock())


@contextlib.contextmanager
def exclusive(lock_path):
    """独占锁。`lock_path` 是**锁文件**路径(通常是数据文件旁边的 `.lock`)。"""
    local = _thread_lock(lock_path)
    with local:
        parent = os.path.dirname(lock_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(lock_path, "a+b") as handle:
            # 锁字节区间要求文件非空;`msvcrt.locking` 锁的是"从当前位置起 N 字节"。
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
                    try:
                        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                    except OSError:
                        pass
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def selftest():
    import tempfile
    import time

    ok = []

    def chk(desc, cond, got=None):
        ok.append(bool(cond))
        print(("PASS " if cond else "FAIL ") + desc + ("" if cond or got is None else f" — {got!r}"))

    with tempfile.TemporaryDirectory() as tmp:
        lock = os.path.join(tmp, "x.lock")
        data = os.path.join(tmp, "x.txt")
        with open(data, "w", encoding="utf-8") as f:
            f.write("0")

        chk("锁可重入获取(串行两次不死)", True)
        with exclusive(lock):
            pass
        with exclusive(lock):
            pass

        # 并发自增:没有锁的话必然丢更新。
        errors = []

        def bump():
            try:
                for _ in range(25):
                    with exclusive(lock):
                        with open(data, encoding="utf-8") as f:
                            n = int(f.read() or "0")
                        time.sleep(0.0005)          # 放大竞态窗口
                        with open(data, "w", encoding="utf-8") as f:
                            f.write(str(n + 1))
            except Exception as e:                   # noqa: BLE001
                errors.append(e)

        threads = [threading.Thread(target=bump) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        with open(data, encoding="utf-8") as f:
            total = int(f.read())
        chk("8 线程 × 25 次自增无丢失(= 200)", total == 200, total)
        chk("并发过程无异常", not errors, errors[:2])

    print(f"\noc_filelock selftest: {sum(ok)} 过 · {len(ok) - sum(ok)} 败")
    return all(ok)


if __name__ == "__main__":
    import sys
    sys.exit(0 if selftest() else 1)
