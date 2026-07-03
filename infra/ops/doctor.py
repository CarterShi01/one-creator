#!/usr/bin/env python3
"""doctor.py — 系统漂移体检(ADR 0058)。对照 infra/system.yaml 查现实,红即 lark 告警。

data-driven:检查逻辑全由 system.yaml 每组件的 `doctor.check` 驱动(改清单即改体检,不硬编码路径)。
Phase 0 的 gateway 停摆 9 天,在此设计下 = doctor 首日一行红。

check 类型(见 system.yaml 头注释):
  container:<name>  host-cron:<pat>  gateway:<profile>  backup-age:<dir>:<小时>
  port:<host>:<port>  path:<相对路径>  declared(只声明不检)

用法:
  python3 infra/ops/doctor.py            # 体检,红则退出 1 + lark 告警(除非 --no-alert)
  python3 infra/ops/doctor.py --no-alert # 只打印不告警
  python3 infra/ops/doctor.py --selftest # 离线红绿例(不碰真环境)
只读:doctor 报告漂移,绝不自动修(修是人/runbook 的事;自动修=又一个可能坏的执行面)。
"""
import os, sys, subprocess, time

try:
    import yaml
except ImportError:
    sys.exit("ERROR: 需要 PyYAML")

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))   # infra/ops/ → 仓库根


def _sh(cmd, timeout=10):
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout
    except Exception:
        return 1, ""


def check_container(name):
    rc, out = _sh("docker ps --format '{{.Names}}'")
    return (name in out.split()), f"docker ps {'含' if name in out.split() else '缺'} {name}"


def check_host_cron(pat):
    rc, out = _sh("crontab -l 2>/dev/null")
    ok = pat in out
    return ok, f"crontab {'含' if ok else '缺'} '{pat}'"


def check_gateway(profile):
    rc, out = _sh("docker exec oc-hermes-agent hermes gateway list 2>/dev/null")
    # 行形如 "  ✓ default (current) — PID 399" 或 "  ✗ default — not running"
    # ★词边界匹配:profile 名后必须跟空白/(,否则查 dev 会误中 devops(review 修)
    import re as _re
    pat = _re.compile(r"[✓].*\b" + _re.escape(profile) + r"(\s|\(|$)")
    running = any(pat.search(line) or (profile + " " in line and "PID" in line)
                  for line in out.splitlines())
    return running, f"gateway {profile} {'running' if running else 'NOT running'}"


def check_backup_age(spec):
    d, max_h = spec.rsplit(":", 1)
    path = os.path.join(REPO, d)
    rc, out = _sh(f"git -C '{path}' log -1 --format=%ct 2>/dev/null")
    if rc != 0 or not out.strip():
        return False, f"{d} 无 git 或无 commit"
    age_h = (time.time() - int(out.strip())) / 3600
    ok = age_h <= float(max_h)
    return ok, f"{d} 备份 {age_h:.1f}h 前(阈 {max_h}h)"


def check_port(spec):
    host, port = spec.rsplit(":", 1)
    rc, _ = _sh(f"timeout 3 bash -c '</dev/tcp/{host}/{port}' 2>/dev/null")
    return (rc == 0), f"{host}:{port} {'可连' if rc == 0 else '不可连'}"


def check_path(rel):
    p = os.path.join(REPO, rel)
    ok = os.path.exists(p)
    return ok, f"{rel} {'存在' if ok else '缺失'}"


def check_cmd(shell):
    rc, _ = _sh(f"cd '{REPO}' && " + shell)   # 钉 repo 根:cmd 检查可用 repo 相对路径(cron 从哪跑都一样)
    return (rc == 0), f"`{shell}` {'rc=0' if rc == 0 else 'rc≠0'}"


def run_check(check):
    """→ (state, detail):state ∈ ok|red|skip。"""
    if not check or check == "declared":
        return "skip", "只声明(不检)"
    kind, _, arg = check.partition(":")
    dispatch = {
        "container": check_container, "host-cron": check_host_cron,
        "gateway": check_gateway, "backup-age": check_backup_age,
        "port": check_port, "path": check_path, "cmd": check_cmd,
    }
    fn = dispatch.get(kind)
    if not fn:
        return "skip", f"未知 check 类型 {kind}"
    ok, detail = fn(arg)
    return ("ok" if ok else "red"), detail


def doctor(system_yaml=None, alert=True):
    sy = system_yaml or os.path.join(REPO, "infra", "system.yaml")
    comps = (yaml.safe_load(open(sy, encoding="utf-8")) or {}).get("components", []) or []
    reds, lines = [], []
    for c in comps:
        state, detail = run_check((c.get("doctor") or {}).get("check"))
        icon = {"ok": "✓", "red": "✗", "skip": "·"}[state]
        crit = "★" if c.get("critical") else " "
        lines.append(f"{icon}{crit} {c.get('name'):<28} {detail}")
        if state == "red":
            reds.append((c, detail))
    print("\n".join(lines))
    crit_reds = [(c, d) for c, d in reds if c.get("critical")]
    print(f"\n{'✗' if crit_reds else '✓'} doctor: {len(comps)} 组件 · "
          f"{len(reds)} 红(其中 {len(crit_reds)} 关键)")
    if crit_reds and alert:
        msg = "🩺 系统体检告警:\n" + "\n".join(f"✗ {c['name']}: {d}" for c, d in crit_reds)
        ln = os.path.join(REPO, "brain-mcp", "bridge", "housekeeping", "lark_notify.py")
        try:  # list-args 免 shell 引号坑(msg 含单引号/换行时 f-string 拼 shell 会炸,review 修)
            subprocess.run(["python3", ln, "send", msg], timeout=30, capture_output=True)
        except Exception:
            pass
    return 1 if crit_reds else 0


def _selftest():
    import tempfile, json
    ok = True

    def chk(n, c):
        nonlocal ok
        print(("✓" if c else "✗"), n)
        ok = ok and c

    # check 分发:path 检真实存在的仓库文件 = ok;不存在 = red;declared = skip
    chk("path 命中存在文件 → ok", run_check("path:infra/system.yaml")[0] == "ok")
    chk("path 缺失 → red", run_check("path:no/such/file")[0] == "red")
    chk("declared → skip", run_check("declared")[0] == "skip")
    chk("空 check → skip", run_check(None)[0] == "skip")
    chk("未知类型 → skip", run_check("bogus:x")[0] == "skip")
    # 假 system.yaml:一个 critical path-red → doctor 返回 1;--no-alert 不发
    d = tempfile.mkdtemp()
    sy = os.path.join(d, "system.yaml")
    yaml.safe_dump({"components": [
        {"name": "good", "layer": "data-store", "critical": True, "doctor": {"check": "path:infra/system.yaml"}},
        {"name": "bad", "layer": "data-store", "critical": True, "doctor": {"check": "path:no/such"}},
        {"name": "noncrit", "layer": "host", "critical": False, "doctor": {"check": "path:no/such"}},
        {"name": "declared-only", "layer": "data-store", "doctor": {"check": "declared"}},
    ]}, open(sy, "w"))
    rc = doctor(system_yaml=sy, alert=False)
    chk("critical red → doctor rc=1", rc == 1)
    # 全绿(把 bad 去掉)→ rc=0
    yaml.safe_dump({"components": [
        {"name": "good", "layer": "data-store", "critical": True, "doctor": {"check": "path:infra/system.yaml"}},
        {"name": "declared-only", "layer": "data-store", "doctor": {"check": "declared"}},
    ]}, open(sy, "w"))
    chk("无 critical red → doctor rc=0", doctor(system_yaml=sy, alert=False) == 0)
    print("\n" + ("== doctor selftest PASS ==" if ok else "== doctor selftest FAIL =="))
    return 0 if ok else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(_selftest())
    sys.exit(doctor(alert="--no-alert" not in sys.argv))
