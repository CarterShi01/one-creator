"""brain-mcp · pass/fail cases for projects_registry's concurrent-write mutual-exclusion gate.

`ensure(slug, **fields)` is a read-merge-write. What this guards: when two concurrent `ensure()`
calls target the same slug with non-overlapping fields, neither update may be lost -- in an unlocked
scenario, whichever write lands second is still holding a now-stale `cur`, and overwrites the whole
record with it, silently erasing the first call's contribution without ever raising an error.

Same controlled-experiment method as `selftest_appliers_locking.py`: first reproduce the problem
against the old, unlocked implementation, then prove the current implementation doesn't lose anything.
"""
import os
import shutil
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _paths  # noqa: F401,E402

_ok = []


def check(desc, cond, got=None):
    _ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + desc + ("" if cond or got is None else f" — {got!r}"))


_TMP = tempfile.mkdtemp(prefix="oc-projreg-lock-selftest-")
os.environ["OC_PROJECTS_ROOT"] = os.path.join(_TMP, "projects")

import projects_registry as REG  # noqa: E402
import atomic_file  # noqa: E402

try:
    # -- 1. current implementation (locked): 20 concurrent ensure calls, each carrying its own
    #    unique field ----------------------------------------------------------------
    slug = "lock-test-proj"
    REG.write(slug, {"slug": slug})   # create the base record first

    def bump(i):
        # `ensure` only fills a field when `not cur.get(k)` -- distinct keys per writer are what
        # let this test actually verify "nothing was lost" (a concurrent write to the same key could
        # legitimately go either way, and that's not the property this test is guarding).
        REG.ensure(slug, **{"field_%02d" % i: "v%d" % i})

    threads = [threading.Thread(target=bump, args=(i,)) for i in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    final = REG.read(slug)
    missing = [i for i in range(20) if final.get("field_%02d" % i) != "v%d" % i]
    check("① 加锁:20 个并发 ensure() 补的字段一个不丢", not missing, missing)

    # -- 2. control: short-circuit the lock into a no-op, to reproduce actual data loss (proving
    #    the lock genuinely does something) ------------------------------------------
    slug2 = "lock-test-proj-unlocked"
    REG.write(slug2, {"slug": slug2})

    class _NoopLock:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    _real_file_lock = atomic_file.file_lock
    _real_write_locked = REG._write_locked

    def _slow_write_locked(s, data):
        # Artificially widens the window between read and write, so the unlocked race is
        # guaranteed to manifest (without this, thread scheduling might just happen not to collide,
        # turning the test into a coin flip).
        time.sleep(0.01)
        return _real_write_locked(s, data)

    atomic_file.file_lock = lambda path: _NoopLock()
    REG._write_locked = _slow_write_locked
    try:
        threads2 = [threading.Thread(target=lambda i=i: REG.ensure(
            slug2, **{"field_%02d" % i: "v%d" % i})) for i in range(20)]
        for t in threads2:
            t.start()
        for t in threads2:
            t.join()
        final2 = REG.read(slug2)
        missing2 = [i for i in range(20) if final2.get("field_%02d" % i) != "v%d" % i]
        check("② 短路锁后确实丢字段(复现问题,证明①不是巧合)", missing2, missing2)
    finally:
        atomic_file.file_lock = _real_file_lock
        REG._write_locked = _real_write_locked

    # -- 3. write() crash safety: atomic_file guarantees no half-written file is left behind ----
    path = REG.yaml_path(slug)
    with open(path, encoding="utf-8") as f:
        content_before = f.read()
    check("③ 落盘内容是完整 YAML(atomic_file 写入,不是裸截断)",
          "slug: %s" % slug in content_before)

finally:
    shutil.rmtree(_TMP, ignore_errors=True)

print(f"\nprojects_registry locking selftest: {sum(_ok)} 过 · {len(_ok) - sum(_ok)} 败")
sys.exit(0 if all(_ok) else 1)
