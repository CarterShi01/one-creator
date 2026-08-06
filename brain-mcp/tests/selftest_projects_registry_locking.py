"""brain-mcp · projects_registry 并发写互斥闸的红绿例(ADR 0097 W6)。

`ensure(slug, **fields)` 是 read→merge→write。这条守的是:两个并发 `ensure()`
各自带着**不重叠**的字段调用同一个 slug 时,两份都不能丢 —— 无锁场景下,后写的
会拿着一份已经过期的 `cur` 整份覆盖回去,先写的那次补全静默消失,不报错。

对照实验方法论同 `selftest_appliers_locking.py`:先在无锁的旧实现上复现问题,
再证明现在的实现不丢。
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
    # ── ① 当前实现(加锁):20 个并发 ensure,各带一个独一无二的字段 ──────────
    slug = "lock-test-proj"
    REG.write(slug, {"slug": slug})   # 先建出基础记录

    def bump(i):
        # `ensure` 只在 `not cur.get(k)` 时补 —— 用互不相同的 key 才能验证"没丢"
        # (同 key 并发写,谁赢都合理,不是本测试要守的性质)。
        REG.ensure(slug, **{"field_%02d" % i: "v%d" % i})

    threads = [threading.Thread(target=bump, args=(i,)) for i in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    final = REG.read(slug)
    missing = [i for i in range(20) if final.get("field_%02d" % i) != "v%d" % i]
    check("① 加锁:20 个并发 ensure() 补的字段一个不丢", not missing, missing)

    # ── ② 对照:把锁短路成 no-op,复现"会丢"这件事(证明锁真的在起作用)────────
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
        # 人为拉宽"读到写"之间的窗口,让无锁场景下的竞态**必然**显形
        # (否则线程调度可能凑巧不撞车,测试变成看运气)。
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

    # ── ③ write() 崩溃安全:atomic_file 保证不留半截文件 ────────────────────
    path = REG.yaml_path(slug)
    with open(path, encoding="utf-8") as f:
        content_before = f.read()
    check("③ 落盘内容是完整 YAML(atomic_file 写入,不是裸截断)",
          "slug: %s" % slug in content_before)

finally:
    shutil.rmtree(_TMP, ignore_errors=True)

print(f"\nprojects_registry locking selftest: {sum(_ok)} 过 · {len(_ok) - sum(_ok)} 败")
sys.exit(0 if all(_ok) else 1)
