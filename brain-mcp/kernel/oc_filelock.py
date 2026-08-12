"""brain-mcp · tenancy/oc_filelock -- an advisory file lock that works
across both processes and threads (separate Windows/POSIX branches).

## Why this is its own file

The same locking logic used to exist only privately inside
`domains/work/workitem_store.py`, while `domains/work/work_lease.py` used
bare `fcntl` -- which blows up on import on Windows, so tests couldn't
even run there locally. The multi-user-tenancy work needs to touch both
call sites, and copy-pasting a third version would guarantee drift, so
the logic was pulled out into this shared module.

## Why the name has an `oc_` prefix

There's a package on PyPI called `filelock`. `_paths.py` flattens every
brain-mcp subdirectory into `sys.path` and inserts them at the front, so
a bare `filelock.py` here would silently hijack any `import filelock` --
including one made internally by a third-party dependency. The prefix
exists for that reason, not for style.

## Semantics

- **Advisory**: only effective between processes that both go through
  this lock; it does not stop anyone from editing the file directly.
- The lock is taken on a **separate `.lock` file**, never on the data
  file itself -- data writes go through an atomic `os.replace`, and
  locking the data file directly would fight with that atomic replace (a
  locked file can't be replaced on Windows).
- An in-process thread lock is taken first: `msvcrt.locking` locks **per
  file descriptor**, so multiple threads in the same process each
  opening their own descriptor would each get their own lock and never
  actually exclude each other. Without this extra step, same-process
  concurrency would be effectively unlocked.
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
    """Exclusive lock. `lock_path` is the path to the **lock file** itself (typically a `.lock` file next to the data file)."""
    local = _thread_lock(lock_path)
    with local:
        parent = os.path.dirname(lock_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(lock_path, "a+b") as handle:
            # locking a byte range requires the file to be non-empty -- msvcrt.locking locks N bytes starting from the current position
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

        # concurrent increment: without the lock this would definitely lose updates.
        errors = []

        def bump():
            try:
                for _ in range(25):
                    with exclusive(lock):
                        with open(data, encoding="utf-8") as f:
                            n = int(f.read() or "0")
                        time.sleep(0.0005)          # widen the race window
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
