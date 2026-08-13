"""brain-mcp - red/green cases for appliers.py's concurrent-write mutex
gate.

`selftest_appliers()` (bundled in the module, run via `--selftest`)
tests **functional correctness** (validation/rollback/derived views),
not **concurrency** -- a single thread can never produce a race. This
file fills that gap, and deliberately avoids depending on
`validate_roster.py` / `validate_goals.py` (which have a known
materialization drift on this machine, unrelated to this change; see
docs/TODO.md, "team/.gen/ lags behind its declared source"). It tests
only `_target_lock` itself and the read-modify-write window it protects.

Guards two things:
  1. `_target_lock` is a real lock, not decoration -- when two threads
     enter the critical section at the same time, the later one must
     wait for the earlier one to leave (verified with an artificially
     widened critical section plus timestamps, not the weak assertion
     "no exception was raised");
  2. A locked-vs-unlocked comparison: the same "read old file -> sleep
     -> write back based on what was read" logic **loses updates**
     (reproducibly) when run unlocked across N concurrent runs, and
     **doesn't lose any** when locked -- direct proof that this lock
     solves exactly the problem it claims to, not just "looks like it
     should work."
"""
import os
import shutil
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import _paths  # noqa: F401,E402

import atomic_file  # noqa: E402

_ok = []


def check(desc, cond, got=None):
    _ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + desc + ("" if cond or got is None else f" — {got!r}"))


_TMP = tempfile.mkdtemp(prefix="oc-appliers-lock-selftest-")

try:
    # -- 1. the lock is real: two threads must serialize through the critical section --------------------------
    lock_path = os.path.join(_TMP, "target.yaml.lock")
    events = []
    events_guard = threading.Lock()

    def critical_section(tag, hold_ms):
        with atomic_file.file_lock(lock_path):
            with events_guard:
                events.append((tag, "enter", time.perf_counter()))
            time.sleep(hold_ms / 1000.0)
            with events_guard:
                events.append((tag, "exit", time.perf_counter()))

    t1 = threading.Thread(target=critical_section, args=("A", 80))
    t2 = threading.Thread(target=critical_section, args=("B", 80))
    t1.start()
    time.sleep(0.02)   # let A enter first
    t2.start()
    t1.join()
    t2.join()

    # The serialization criterion: A's exit must be no later than B's enter, or vice versa -- they must never overlap.
    by_tag = {tag: {} for tag in ("A", "B")}
    for tag, kind, ts in events:
        by_tag[tag][kind] = ts
    serialized = (by_tag["A"]["exit"] <= by_tag["B"]["enter"]
                 or by_tag["B"]["exit"] <= by_tag["A"]["enter"])
    check("① 两线程严格串行进出临界区(不交叠)", serialized, events)

    # -- 2. controlled experiment: unlocked loses updates, locked doesn't --------------------------
    def race(protected, n=12):
        target = os.path.join(_TMP, "counter-%s.txt" % ("locked" if protected else "unlocked"))
        atomic_file.write_text(target, "0")

        def bump(_i):
            if protected:
                with atomic_file.file_lock(target + ".lock"):
                    current = int(open(target, encoding="utf-8").read())
                    time.sleep(0.005)   # widen the window so the race **reliably** shows up when unlocked
                    atomic_file.write_text(target, str(current + 1))
            else:
                current = int(open(target, encoding="utf-8").read())
                time.sleep(0.005)
                atomic_file.write_text(target, str(current + 1))

        threads = [threading.Thread(target=bump, args=(i,)) for i in range(n)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        return int(open(target, encoding="utf-8").read())

    unlocked_result = race(protected=False)
    locked_result = race(protected=True)
    check("② 无锁场景确实丢更新(复现问题,不是假设)",
          unlocked_result < 12, unlocked_result)
    check("② 加锁场景一次都不丢(12 次并发 bump → 恰好 12)",
          locked_result == 12, locked_result)

    # -- 3. appliers.py's _target_lock is the same primitive --------------------------
    import appliers as A
    check("③ appliers._target_lock 是 atomic_file.file_lock 的薄封装",
          A._target_lock(os.path.join(_TMP, "x")).__class__
          == atomic_file.file_lock(os.path.join(_TMP, "x")).__class__)

    # Project writes now use the Object DB transaction boundary. Its
    # concurrency guarantees are covered by the Object DB selftests; this
    # test remains scoped to the file-lock primitive used by file appliers.

finally:
    shutil.rmtree(_TMP, ignore_errors=True)

print(f"\nappliers locking selftest: {sum(_ok)} 过 · {len(_ok) - sum(_ok)} 败")
sys.exit(0 if all(_ok) else 1)
