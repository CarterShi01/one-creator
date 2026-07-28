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
import json, os, re, sys, subprocess, time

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


# ── 体检结果落盘 ────────────────────────────────────────────────────────────────
#
# 为什么要落盘:座舱快照的 health 源**不该在 HTTP 请求路径上跑这 38 个 check**
# (12 次 `docker ps` + 一次 `docker exec` 钻进别的容器,最坏 38×timeout)。
# doctor 本来就要跑(cron),让它顺手把结果写下来,快照改成**读**这份结果 = 一次跑、两处用。
#
# 这同时把 2026-07-27 那个递归**从结构上**消灭掉:快照不再调用 doctor,
# 那条 snapshot → doctor → snapshot 的环就不存在了,而不是靠一条字符串断言拦着。
STATE_PATH = os.path.join(REPO, "infra", ".state", "health.json")

# `backup-age:` 类 check 的 detail 里已经带着算好的小时数(形如 "12.3h 前")。
# 直接从那里取,**不为了这个数再跑一次 git log** —— `infra_view` 原本就是那么干的
# (每个 backup-age 组件白多一次 subprocess),现在那条路改成读本文件落的盘。
_BACKUP_AGE_RE = re.compile(r"([\d.]+)h 前")


def freshness_hours(check, detail):
    """该组件的新鲜度(小时)。非 backup-age 类无此度量 → None。

    公开给 `infra_view` 复用:它原本自己又跑一次 `check_backup_age` 只为拿这个数,
    等于每个 backup-age 组件白多一次 subprocess。
    """
    if not str(check or "").startswith("backup-age:"):
        return None
    m = _BACKUP_AGE_RE.search(str(detail or ""))
    return float(m.group(1)) if m else None


def _write_state(results):
    try:
        os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
        tmp = STATE_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"at": time.time(), "results": results}, f, ensure_ascii=False, indent=2)
        os.replace(tmp, STATE_PATH)      # 原子替换:读侧永远看到完整 JSON,不会读到写一半的
    except Exception as e:
        print(f"(体检结果落盘失败,不影响本次输出:{type(e).__name__}: {e})")


def check_cmd(shell, timeout=10):
    rc, _ = _sh(f"cd '{REPO}' && " + shell, timeout=timeout)   # 钉 repo 根:cmd 检查可用 repo 相对路径(cron 从哪跑都一样)
    return (rc == 0), f"`{shell}` {'rc=0' if rc == 0 else 'rc≠ 0'}"


# ★ 自指禁令 —— doctor **不允许**跑任何会构建 snapshot 的东西。
#
# 2026-07-27 真实事故:`cockpit-data-endpoint` 的 check 写成了裸跑
# `python3 brain-mcp/serve/cockpit_routes.py`,而那个模块的 `__main__` 是完整 selftest →
# `snapshot.build()` → `health.components()` → `doctor.run_check()` → 再跑一遍它。
# 回到起点 = fork bomb。现场打到 **1763 PIDs / 5.44GiB / 159% CPU**。
#
# 为什么是黑名单而不是"修那一条":当时 system.yaml 里的**注释已经写对了**
# ("探针只碰 /cockpit/health、不测 snapshot 构建本身"),错的是底下那行命令 ——
# 意图对、实现偏了。靠人读注释拦不住这类错,得让它跑不起来。
SNAPSHOT_ENTRYPOINTS = (
    # 2026-07-28:dumper/ 并入 brain-mcp 后的新落点。**这条清单按路径字符串匹配** ——
    # 搬家忘了改 = 防线对新路径失效。`_selftest()` 里那条断言会大声报红。
    "brain-mcp/projection/snapshot.py",
    "/cockpit/snapshot",
)


def _self_referential(shell):
    """这条 cmd 会不会又跑回 snapshot。命中则拒绝执行。"""
    s = str(shell)
    if "cockpit_routes.py" in s and "--health-selftest" not in s:
        return "cockpit_routes.py 裸跑 = 完整 selftest = 建 snapshot;该用 --health-selftest"
    for ep in SNAPSHOT_ENTRYPOINTS:
        if ep in s:
            return f"命中 snapshot 入口 {ep}"
    return None


def run_check(check, timeout_s=None):
    """→ (state, detail):state ∈ ok|red|skip。

    `timeout_s`:来自 system.yaml 的**声明级**超时。不写则用 `_sh` 的 10s 默认。
    为什么要可声明:38 个组件里有快有慢(`docker exec` 进另一个容器跑命令就不快),
    一刷子 10s 要么把慢的误判成红、要么为了迁就慢的把所有人都拖长。
    """
    if not check or check == "declared":
        return "skip", "只声明(不检)"
    kind, _, arg = check.partition(":")
    if kind == "cmd":
        why = _self_referential(arg)
        if why:
            # 标红而不是抛:一条写错的 check 不该带倒整份体检,但必须刺眼到没人能忽略它。
            return "red", f"☠ 拒绝执行(自指,会递归建 snapshot):{why}"
        ok, detail = check_cmd(arg, timeout=int(timeout_s or 10))
        return ("ok" if ok else "red"), detail
    dispatch = {
        "container": check_container, "host-cron": check_host_cron,
        "gateway": check_gateway, "backup-age": check_backup_age,
        "port": check_port, "path": check_path,
    }
    fn = dispatch.get(kind)
    if not fn:
        return "skip", f"未知 check 类型 {kind}"
    ok, detail = fn(arg)
    return ("ok" if ok else "red"), detail


def doctor(system_yaml=None, alert=True):
    sy = system_yaml or os.path.join(REPO, "infra", "system.yaml")
    comps = (yaml.safe_load(open(sy, encoding="utf-8")) or {}).get("components", []) or []
    reds, lines, results = [], [], {}
    for c in comps:
        spec = c.get("doctor") or {}
        state, detail = run_check(spec.get("check"), timeout_s=spec.get("timeout_s"))
        results[str(c.get("name"))] = {
            "state": state, "detail": detail,
            # 座舱的 infra 产能视角要这个度量。写在这 = 它不用再自己跑一遍 check。
            "freshness_hours": freshness_hours(spec.get("check"), detail),
        }
        icon = {"ok": "✓", "red": "✗", "skip": "·"}[state]
        crit = "★" if c.get("critical") else " "
        lines.append(f"{icon}{crit} {c.get('name'):<28} {detail}")
        if state == "red":
            reds.append((c, detail))
    print("\n".join(lines))
    if system_yaml is None:          # 只有跑真 system.yaml 才落盘(selftest 用临时文件,不该污染)
        _write_state(results)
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

    def chk(n, c, got=None):
        nonlocal ok
        print(("✓" if c else "✗"), n, "" if c or got is None else f" | got: {got!r}")
        ok = ok and c

    # check 分发:path 检真实存在的仓库文件 = ok;不存在 = red;declared = skip
    chk("path 命中存在文件 → ok", run_check("path:infra/system.yaml")[0] == "ok")
    chk("path 缺失 → red", run_check("path:no/such/file")[0] == "red")
    chk("declared → skip", run_check("declared")[0] == "skip")
    chk("空 check → skip", run_check(None)[0] == "skip")
    chk("未知类型 → skip", run_check("bogus:x")[0] == "skip")

    # ── 自指禁令(2026-07-27 fork bomb 的防线)────────────────────────────────
    # 判据要**证明它真的没执行**,而不只是返回 red:所以挑一条"若执行必 rc=0"的命令,
    # 断言它照样是 red —— red 只可能来自拒绝,不可能来自执行结果。
    st, det = run_check("cmd:python3 brain-mcp/projection/snapshot.py --selftest")
    chk("cmd 命中 snapshot 入口 → 拒绝执行(标红)", st == "red" and "拒绝执行" in det, (st, det))
    st, det = run_check("cmd:python3 brain-mcp/serve/cockpit_routes.py")
    chk("cmd 裸跑 cockpit_routes.py → 拒绝执行", st == "red" and "拒绝执行" in det, (st, det))
    chk("带 --health-selftest 的不被误伤",
        _self_referential("python3 brain-mcp/serve/cockpit_routes.py --health-selftest") is None)
    chk("普通 cmd 不被误伤", _self_referential("test -f README.md") is None)

    # ── 声明级 timeout ────────────────────────────────────────────────────────
    t0 = time.time()
    st, _ = run_check("cmd:sleep 5", timeout_s=1)
    chk("timeout_s=1 能掐断 sleep 5(标红且 <3s 返回)",
        st == "red" and time.time() - t0 < 3, f"{time.time() - t0:.1f}s")

    # ── 真 system.yaml 里不许再出现自指 check ────────────────────────────────
    real = (yaml.safe_load(open(os.path.join(REPO, "infra", "system.yaml"), encoding="utf-8"))
            or {}).get("components", []) or []
    bad = [c.get("name") for c in real
           if str((c.get("doctor") or {}).get("check") or "").startswith("cmd:")
           and _self_referential(str((c.get("doctor") or {}).get("check"))[4:])]
    chk("真 system.yaml 无自指 check", not bad, bad)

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
