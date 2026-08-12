#!/usr/bin/env python3
"""records_sweep.py — 文档标准的脑侧兜底执法 + substrate 漂移体检(ADR 0061 ⑨)。

为什么存在:GitHub CI 只在 t2 项目有;t0/t1 项目的 records 纪律没有远端执法者。
脑是唯一看得到全部本机项目(registry)的位置 → 借 ADR 0059 "sweep 单采集" 模式,
从这里扫一遍。两个模式(doctor 经 system.yaml `cmd:` 调用,ADR 0058 data-driven):

  --drift   声明↔现实:registry 的 substrate vs 就地推导 —— 漂移即 rc=1(doctor 红,该刷 registry)
  --sweep   纪律兜底:对每个本机项目,若装了 records 标准(docs/adr/scripts/validate-adr.py),
            在其 repo 内跑 validator,汇总 pass/fail —— **只报告不阻断(恒 rc=0)**;
            fail 明细进 stdout(doctor 的 cmd 检查只看 rc,所以 sweep 不当红灯,当巡逻日报)
  --selftest 离线红绿例(临时 registry,不碰真环境)

真孤儿检测(卡已关但 work 文档还活)需联看板,留 board 侧后续;此处先把"能确定性判"的做实。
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
    """substrate 声明 vs 事实。漂移/该声明而未声明 → rc 1。"""
    bad = []
    for rec in R.list_all():
        slug, wd = rec.get("slug"), rec.get("local_workdir")
        actual = R.derive_substrate(wd)
        if actual is None:
            continue   # 本机无句柄(远程项目)→ 本检查不管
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
    """对每个装了 records 标准的本机项目跑其 repo 内 validator;只报告不阻断。"""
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
        # t0 / t1 / t2 三档真目录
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
        # 制造漂移:t1 项目升 t2(加 remote),声明未刷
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
