#!/usr/bin/env python3
"""records_sweep.py -- brain-side backstop enforcement of the records
standard, plus a substrate-drift health check.

Why this exists: GitHub CI only runs on t2 projects; t0/t1 projects have
no remote enforcer for records discipline. The brain is the only place
that can see every local project (via the registry), so it borrows the
single-collector "sweep" pattern used elsewhere and scans from here. It
has two modes, both invoked by doctor through system.yaml's `cmd:`
(data-driven):

  --drift    declared vs. actual: registry substrate vs. locally derived
             substrate -- any drift is rc=1 (doctor goes red; time to
             refresh the registry)
  --sweep    discipline backstop: for every local project that has the
             records standard installed
             (docs/adr/scripts/validate-adr.py), run its validator inside
             that repo and aggregate pass/fail -- **reports only, never
             blocks (always rc=0)**; failure detail goes to stdout
             (doctor's cmd check only looks at rc, so sweep acts as a
             patrol report, not a red light)
  --selftest offline pass/fail cases (temporary registry, never touches
             the real environment)

True orphan detection (card closed but its work doc still alive) needs to
cross-reference the board and is left for a board-side follow-up; this
module only implements the part that can be judged deterministically.
"""
import os
import subprocess
import sys

# 本脚本从 brain-mcp/ 根移进 offline/housekeeping 后，原来的同目录注入只会让
# housekeeping 自己可导入，重构后的 domains/project/projects_registry.py 不再可见。
# 所有其它离线入口与 selftest 都经根级 `_paths` 建立扁平导入面；这里必须走同一条。
_BRAIN_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _BRAIN_ROOT not in sys.path:
    sys.path.insert(0, _BRAIN_ROOT)
import _paths  # noqa: F401,E402
import projects_registry as R  # noqa: E402


def drift():
    """Declared substrate vs. actual fact. Drift, or something that should be declared but isn't, yields rc 1."""
    bad = []
    for rec in R.list_all():
        slug, wd = rec.get("slug"), rec.get("local_workdir")
        actual = R.derive_substrate(wd)
        if actual is None:
            continue   # no local handle (remote project) -> out of scope for this check
        declared = rec.get("substrate")
        if declared != actual:
            bad.append(f"  ✗ {slug}: 声明 substrate={declared!r} ≠ 事实 {actual!r}"
                       f"(跑 projects_registry.py ensure {slug} {wd} 刷新)")
    if bad:
        print(f"✗ substrate 漂移 {len(bad)} 处(ADR 0061 ⑨:声明=推导缓存,漂移即红):")
        print("\n".join(bad))
        return 1
    print("✓ substrate 声明↔事实一致")
    return 0


def sweep():
    """Runs the in-repo validator for every local project that has the records standard installed; reports only, never blocks."""
    rows, fails = [], 0
    for rec in R.list_all():
        slug, wd = rec.get("slug"), rec.get("local_workdir")
        wd = os.path.abspath(os.path.expanduser(wd)) if wd else None
        if not wd or not os.path.isdir(wd):
            continue
        vad = os.path.join(wd, "docs", "adr", "scripts", "validate-adr.py")
        if not os.path.isfile(vad):
            rows.append(f"  · {slug}: 未装 records 承载标准(install-context 补装即入巡逻)")
            continue
        try:
            r = subprocess.run([sys.executable, vad, "docs/adr"], cwd=wd,
                               capture_output=True, text=True, timeout=120)
        except (OSError, subprocess.TimeoutExpired) as e:
            rows.append(f"  ✗ {slug}: validator 没跑起来({e})")
            fails += 1
            continue
        if r.returncode == 0:
            rows.append(f"  ✓ {slug}: 记录纪律绿")
        else:
            fails += 1
            tail = "\n".join((r.stdout + r.stderr).strip().splitlines()[-5:])
            rows.append(f"  ✗ {slug}: validator 红 ——\n" + "\n".join("      " + ln for ln in tail.splitlines()))
    print(f"== records sweep(脑侧兜底,{len(rows)} 项目;fail={fails};只报告不阻断)==")
    print("\n".join(rows) if rows else "  (registry 无本机项目)")
    return 0


def _selftest():
    import tempfile
    ok = True

    def chk(name, cond):
        nonlocal ok
        print(("✓" if cond else "✗"), name)
        ok = ok and cond

    with tempfile.TemporaryDirectory() as td:
        os.environ["OC_PROJECTS_ROOT"] = os.path.join(td, "projects")
        # real directories for all three substrate tiers: t0 / t1 / t2
        t0 = os.path.join(td, "p0"); os.makedirs(t0)
        t1 = os.path.join(td, "p1"); os.makedirs(t1)
        subprocess.run(["git", "-C", t1, "init", "-q"], check=True)
        t2 = os.path.join(td, "p2"); os.makedirs(t2)
        subprocess.run(["git", "-C", t2, "init", "-q"], check=True)
        subprocess.run(["git", "-C", t2, "remote", "add", "origin", "https://example.com/x.git"], check=True)
        chk("derive: 裸目录=t0", R.derive_substrate(t0) == "t0")
        chk("derive: 本地 git=t1", R.derive_substrate(t1) == "t1")
        chk("derive: git+remote=t2", R.derive_substrate(t2) == "t2")
        rec = R.ensure("p1", local_workdir=t1)
        chk("ensure 推导写入 substrate", rec.get("substrate") == "t1")
        chk("drift 绿", drift() == 0)
        # manufacture drift: promote a t1 project to t2 (add a remote) without refreshing its declaration
        subprocess.run(["git", "-C", t1, "remote", "add", "origin", "https://example.com/y.git"], check=True)
        chk("drift 红(声明 t1 事实 t2)", drift() == 1)
        rec = R.ensure("p1", local_workdir=t1)
        chk("ensure 重跑刷新声明 → drift 复绿", rec.get("substrate") == "t2" and drift() == 0)
        chk("sweep 恒 rc=0(未装标准项目只列不红)", sweep() == 0)
    print("\n== records_sweep selftest", "PASS ==" if ok else "FAIL ==")
    return 0 if ok else 1


if __name__ == "__main__":
    arg = (sys.argv[1] if len(sys.argv) > 1 else "--sweep")
    if arg in ("--drift", "--sweep"):
        # 独立诊断入口(doctor.py `cmd:` 直调),不经 server.py 的 app 组装 —— 补同一条
        # Storage 接线(ADR 0113 后 projects_registry.root() 不再有 HERMES_HOME 兜底)。
        # --selftest 走自己的隔离 OC_PROJECTS_ROOT,不接线(接了反而会盖过隔离根)。
        import memory_space  # noqa: E402  (wire_storage_custody 的必选参数,本脚本不用它)
        import storage_port  # noqa: E402
        storage_port.wire_storage_custody(memory_space)
    if arg == "--drift":
        sys.exit(drift())
    if arg == "--sweep":
        sys.exit(sweep())
    if arg == "--selftest":
        sys.exit(_selftest())
    print(__doc__)
    sys.exit(2)
