"""brain-mcp · appliers.py 并发写互斥闸的红绿例(ADR 0097 W6)。

`selftest_appliers()`(模块自带,`--selftest` 跑)测的是**功能正确性**(校验/回滚/派生视图),
不测**并发**——单线程跑不出竞态。本文件补那一块,且刻意不依赖 `validate_roster.py`/
`validate_goals.py`(它们在这台机器上有已知的、与本次改动无关的物化漂移,见
docs/TODO.md「team/.gen/ 比声明源落后」),只测 `_target_lock` 本身与它保护的
读-改-写窗口。

守两件事:
  ① `_target_lock` 是真锁,不是摆设 —— 两个线程同时进临界区,后进的必须等前一个出来
     (用一段人为拉长的临界区 + 时间戳验证,不是"没抛异常"这么弱的断言);
  ② 有锁 vs 无锁的对照:同一段"读旧文件→睡一下→按读到的值写回"逻辑,
     无锁跑 N 次并发会**丢更新**(可复现),加锁跑 N 次并发**不丢**——
     直接证明这把锁解决的正是它声称要解决的问题,不是"看起来应该有效"。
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
    # ── ① 锁是真锁:两线程必须串行进临界区 ─────────────────────────────────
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
    time.sleep(0.02)   # 让 A 先进
    t2.start()
    t1.join()
    t2.join()

    # 串行的判据:A 的 exit 必须早于（或等于）B 的 enter，反之亦然 —— 不能交叠。
    by_tag = {tag: {} for tag in ("A", "B")}
    for tag, kind, ts in events:
        by_tag[tag][kind] = ts
    serialized = (by_tag["A"]["exit"] <= by_tag["B"]["enter"]
                 or by_tag["B"]["exit"] <= by_tag["A"]["enter"])
    check("① 两线程严格串行进出临界区(不交叠)", serialized, events)

    # ── ② 对照实验:无锁丢更新,加锁不丢 ────────────────────────────────────
    def race(protected, n=12):
        target = os.path.join(_TMP, "counter-%s.txt" % ("locked" if protected else "unlocked"))
        atomic_file.write_text(target, "0")

        def bump(_i):
            if protected:
                with atomic_file.file_lock(target + ".lock"):
                    current = int(open(target, encoding="utf-8").read())
                    time.sleep(0.005)   # 拉宽窗口,让竞态**必然**在无锁场景下显形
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

    # ── ③ appliers.py 的 _target_lock 就是同一个原语 ───────────────────────
    import appliers as A
    check("③ appliers._target_lock 是 atomic_file.file_lock 的薄封装",
          A._target_lock(os.path.join(_TMP, "x")).__class__
          == atomic_file.file_lock(os.path.join(_TMP, "x")).__class__)

    # ── ④ _apply_project 在真实并发下不产生半截文件(atomic_file.write_text 的
    #     原子替换 + _target_lock 的互斥,双重保证 —— 不依赖 validate_roster)───
    import ingress
    import yaml as _yaml

    core = A._project_core_dir()
    slug = "oc-w6-lock-selftest-proj"
    path = os.path.join(core, f"{slug}.yaml")
    if os.path.isfile(path):
        os.unlink(path)   # 上次跑挂了留下的,清干净重来

    # ⚠️ _apply_project 成功路径末尾会调 `projects_registry.ensure(slug)`,
    # 那个模块默认落 `$HERMES_HOME/projects/<slug>/`(没设 HERMES_HOME 时兜底到
    # 真实 `~/workspace/one-creator/hermes-home/projects/`)——踩过一次真实污染
    # 之后才补的这道隔离:必须显式指到临时目录,不能信任默认值。
    _saved_projects_root = os.environ.get("OC_PROJECTS_ROOT")
    _saved_project_core = os.environ.get("OC_PROJECT_CORE")
    _saved_project_core_allow = os.environ.get("OC_ALLOW_PROJECT_CORE_OVERRIDE")
    os.environ["OC_PROJECTS_ROOT"] = os.path.join(_TMP, "hermes-home-projects")
    temp_core = os.path.join(_TMP, "project-core")
    os.makedirs(temp_core, exist_ok=True)
    shutil.copy2(os.path.join(core, "labels.yaml"), os.path.join(temp_core, "labels.yaml"))
    os.environ["OC_PROJECT_CORE"] = temp_core
    os.environ.pop("OC_ALLOW_PROJECT_CORE_OVERRIDE", None)
    try:
        A._project_core_dir()
        check("④ OC_PROJECT_CORE 没有显式 allow 时 fail-closed", False)
    except RuntimeError:
        check("④ OC_PROJECT_CORE 没有显式 allow 时 fail-closed", True)
    os.environ["OC_ALLOW_PROJECT_CORE_OVERRIDE"] = "1"
    path = os.path.join(temp_core, f"{slug}.yaml")

    try:
        results = []
        errors = []

        def submit(n):
            try:
                it = ingress.validate({
                    "id": "w6-lock-%d" % n, "target": "project", "op": "upsert",
                    "slug": slug, "title": "并发锁自检", "category": "lab",
                    "division": None, "area": "amplifier", "content": "并发写测试"})
                results.append(A._apply_project(it))
            except Exception as e:  # noqa: BLE001
                errors.append(e)

        # 8 个线程同时对**同一个 slug**发起 upsert —— 无锁时旧实现会产生
        # 半截 YAML(裸 truncate write 被并发写打断)或读到彼此覆盖导致的
        # 字段丢失;加了 _target_lock + atomic_file 之后两者都不该发生。
        threads = [threading.Thread(target=submit, args=(i,)) for i in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        check("④ 8 个并发 upsert 全部成功返回(无异常/无锁竞争死锁)",
              len(errors) == 0 and len(results) == 8, errors)
        with open(path, encoding="utf-8") as stream:
            final = _yaml.safe_load(stream)
        check("④ 落盘文件是合法 YAML(不是半截内容)",
              isinstance(final, dict) and final.get("slug") == slug, final)
    finally:
        if os.path.isfile(path):
            os.unlink(path)
        lock_leftover = path + ".lock"
        if os.path.isfile(lock_leftover):
            os.unlink(lock_leftover)
        if _saved_projects_root is None:
            os.environ.pop("OC_PROJECTS_ROOT", None)
        else:
            os.environ["OC_PROJECTS_ROOT"] = _saved_projects_root
        if _saved_project_core is None:
            os.environ.pop("OC_PROJECT_CORE", None)
        else:
            os.environ["OC_PROJECT_CORE"] = _saved_project_core
        if _saved_project_core_allow is None:
            os.environ.pop("OC_ALLOW_PROJECT_CORE_OVERRIDE", None)
        else:
            os.environ["OC_ALLOW_PROJECT_CORE_OVERRIDE"] = _saved_project_core_allow

finally:
    shutil.rmtree(_TMP, ignore_errors=True)

print(f"\nappliers locking selftest: {sum(_ok)} 过 · {len(_ok) - sum(_ok)} 败")
sys.exit(0 if all(_ok) else 1)
