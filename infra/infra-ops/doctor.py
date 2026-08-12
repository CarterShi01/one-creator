#!/usr/bin/env python3
"""System drift check: compare reality against the Infra core declarations and alert
on red.

Data-driven: all check logic comes from Machine/Hand/Component `doctor.check`.

Check kinds:
  container:<name>  host-cron:<pat>  gateway:<profile>  backup-age:<dir>:<hours>
  port:<host>:<port>  path:<repo-relative>  storage:cutover  declared (declared,
  not checked)

Usage:
    python3 infra/infra-ops/doctor.py            # check; red exits 1 and alerts
    python3 infra/infra-ops/doctor.py --no-alert # print only
    python3 infra/infra-ops/doctor.py --selftest # offline cases, no real environment

Read-only: doctor reports drift and never repairs. Repair belongs to a person or a
runbook; auto-repair would be one more execution surface that can break.
"""
import json, os, re, sys, subprocess, time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))   # infra/infra-ops/ → repo root
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from infra import api as infra_api  # noqa: E402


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
    # Lines look like "  ✓ default (current) — PID 399" or "  ✗ default — not running".
    # Word-boundary match: the profile name must be followed by whitespace or `(`,
    # or querying a short name matches a longer one that starts with it.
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


def _storage_env(name):
    value = os.environ.get(name)
    if value:
        return value
    env_file = os.path.join(REPO, ".env")
    try:
        with open(env_file, encoding="utf-8") as stream:
            for line in stream:
                key, separator, raw = line.strip().partition("=")
                if separator and key == name:
                    return raw.strip().strip("\"'")
    except OSError:
        pass
    return ""


def check_storage(mode):
    """Delegate the data-plane proof to Storage's own read-only doctor."""
    root = _storage_env("OC_STORAGE_ROOT")
    if not root or not os.path.isabs(os.path.expanduser(root)):
        return False, "OC_STORAGE_ROOT 未配置为宿主绝对路径"
    command = ["python3", os.path.join(REPO, "storage", "storage-ops", "doctor.py"),
               "--storage-root", os.path.expanduser(root), "--json"]
    if mode == "cutover":
        command.extend(["--require-activation", "--require-backups"])
        snapshots = _storage_env("OC_STORAGE_SNAPSHOT_ROOT")
        if snapshots:
            command.extend(["--snapshot-root", os.path.expanduser(snapshots)])
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=30)
        payload = json.loads(done.stdout or "{}")
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError):
        return False, "Storage doctor 无有效结果"
    errors = len(payload.get("errors") or [])
    warnings = len(payload.get("warnings") or [])
    return done.returncode == 0 and bool(payload.get("ok")), (
        "Storage %s: %d error · %d warning" % (mode, errors, warnings))


# ── Persisting the check results ───────────────────────────────────────────────
#
# The cockpit snapshot's health source must not run these checks on the HTTP
# request path — a dozen `docker ps` calls plus a `docker exec` into another
# container, worst case one timeout per check. doctor runs on cron anyway, so it
# writes the results down and the snapshot reads them: run once, use twice.
#
# This also removes the snapshot → doctor → snapshot recursion structurally rather
# than holding it back with a string assertion.
STATE_PATH = os.path.join(REPO, "infra", ".state", "health.json")

# A `backup-age:` check's detail already carries the computed hour count, so read
# it from there rather than running `git log` again for that one number.
_BACKUP_AGE_RE = re.compile(r"([\d.]+)h 前")


def freshness_hours(check, detail):
    """This component's freshness in hours; None for non-backup-age checks.

    Public so `infra_view` reuses it instead of running `check_backup_age` again
    just for this number.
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
        os.replace(tmp, STATE_PATH)      # atomic: a reader always sees complete JSON, never a partial write
    except Exception as e:
        print(f"(体检结果落盘失败,不影响本次输出:{type(e).__name__}: {e})")


def check_cmd(shell, timeout=10):
    rc, _ = _sh(f"cd '{REPO}' && " + shell, timeout=timeout)   # pin the repo root so cmd checks can use repo-relative paths from any cwd
    return (rc == 0), f"`{shell}` {'rc=0' if rc == 0 else 'rc≠ 0'}"


# Self-reference ban: doctor may not run anything that builds a snapshot.
#
# A check once ran a module whose `__main__` was a full selftest → `snapshot.build()`
# → `health.components()` → `doctor.run_check()` → itself again. Back to the start
# is a fork bomb, and it reached 1763 PIDs / 5.44 GiB / 159% CPU.
#
# A blocklist rather than fixing that one entry, because the declaration's comment
# was already correct ("the probe only touches /cockpit/health, it does not test
# snapshot construction") — the command underneath it was wrong. Intent right,
# implementation off. A comment cannot stop that class of error; making it
# unrunnable can.
SNAPSHOT_ENTRYPOINTS = (
    # This list matches on path strings, so a file move without updating it leaves
    # the defence blind to the new path. The assertion in `_selftest()` goes red.
    "brain-mcp/app/snapshot.py",
    "/cockpit/snapshot",
)


def _self_referential(shell):
    """Whether this cmd loops back into snapshot. A hit refuses to execute."""
    s = str(shell)
    if "cockpit_routes.py" in s and "--health-selftest" not in s:
        return "cockpit_routes.py 裸跑 = 完整 selftest = 建 snapshot;该用 --health-selftest"
    for ep in SNAPSHOT_ENTRYPOINTS:
        if ep in s:
            return f"命中 snapshot 入口 {ep}"
    return None


def run_check(check, timeout_s=None):
    """→ (state, detail) where state ∈ ok|red|skip.

    `timeout_s` is a declaration-level timeout from Infra core, defaulting to
    `_sh`'s 10s. It has to be declarable because components differ widely in speed
    — a `docker exec` into another container is not fast — and one flat timeout
    either misjudges the slow ones as red or slows everyone down for them.
    """
    if not check or check == "declared":
        return "skip", "只声明(不检)"
    kind, _, arg = check.partition(":")
    if kind == "cmd":
        why = _self_referential(arg)
        if why:
            # Red rather than raise: one malformed check must not take down the whole
            # run, but must be glaring enough that nobody ignores it.
            return "red", f"☠ 拒绝执行(自指,会递归建 snapshot):{why}"
        ok, detail = check_cmd(arg, timeout=int(timeout_s or 10))
        return ("ok" if ok else "red"), detail
    dispatch = {
        "container": check_container, "host-cron": check_host_cron,
        "gateway": check_gateway, "backup-age": check_backup_age,
        "port": check_port, "path": check_path, "storage": check_storage,
    }
    fn = dispatch.get(kind)
    if not fn:
        return "skip", f"未知 check 类型 {kind}"
    ok, detail = fn(arg)
    return ("ok" if ok else "red"), detail


def _expectations_for(c, by_target):
    """The assertions on one object.

    In a real run the object carries a `ref` and the assertion table is looked up
    by it. `_selftest` passes in-memory objects with no ref, so it falls back to
    the object's own `doctor` field — a byte-equivalent path, since
    `api.expectations()` derives exactly from it.
    """
    ref = c.get("ref")
    if ref:
        return by_target.get(ref, [])
    probe = infra_api.parse_probe((c.get("doctor") or {}).get("check"),
                                  (c.get("doctor") or {}).get("timeout_s"))
    if probe is None:
        return []
    return [{"name": "%s-check" % c.get("name"), "asserts": ref or "", "probe": probe,
             "severity": "critical" if c.get("critical") else "warn", "source": "derived"}]


def evaluate(items):
    """Run an object's 0..n assertions → an aggregate plus per-assertion detail.

        {"state", "detail", "critical_red", "freshness_hours", "expectations": [...]}

    An object's state is the worst of all its assertions. That follows directly
    from allowing several checks per node: with one green and one red, the object
    is red — the green one must not mask the red.

    The `expectations` detail is for the cockpit, not decoration. With only the
    aggregated `detail`, two assertions get concatenated into one long string in a
    single table cell and a person cannot see *which* one is red — which is exactly
    the information that decides what to fix.

    This function is the only shared entry point for `doctor` and `infra_view`.
    Writing it twice has already gone wrong once: one side read the node's
    `doctor.check` directly, making declared assertions invisible to it while the
    other side already had the new behaviour — one declaration, two paths, two
    answers.
    """
    if not items:
        return {"state": "skip", "detail": "只声明(不检)", "critical_red": False,
                "freshness_hours": None, "expectations": []}
    states, details, critical_red, rows, fresh = [], [], False, [], None
    for item in items:
        probe = item["probe"]
        check = infra_api.render_probe(probe)
        state, detail = run_check(check, timeout_s=probe.get("timeout_s"))
        states.append(state)
        details.append(detail if len(items) == 1 else "%s=%s" % (item["name"], detail))
        if state == "red" and item.get("severity") == "critical":
            critical_red = True
        if fresh is None:
            fresh = freshness_hours(check, detail)
        rows.append({"name": item["name"], "severity": item.get("severity", "warn"),
                     "state": state, "detail": detail,
                     "source": item.get("source", "derived")})
    return {
        "state": "red" if "red" in states else ("ok" if "ok" in states else "skip"),
        "detail": " · ".join(details),
        "critical_red": critical_red,
        "freshness_hours": fresh,
        "expectations": rows,
    }


def doctor(resources=None, alert=True):
    objects = resources if resources is not None else infra_api.resources()
    by_target = infra_api.expectations_by_target()
    reds, lines, results = [], [], {}
    for c in objects:
        got = evaluate(_expectations_for(c, by_target))
        state, detail, critical_red = got["state"], got["detail"], got["critical_red"]
        results[str(c.get("name"))] = {
            "state": state, "detail": detail,
            # The cockpit's infra capacity view needs this metric; writing it here
            # saves that view running the check again.
            "freshness_hours": got["freshness_hours"],
            # Per-assertion detail. An additive key: the health adapter reads only
            #   `state`/`detail` and is unaffected, while the cockpit needs this to
            #   show which assertion is red.
            "expectations": got["expectations"],
        }
        icon = {"ok": "✓", "red": "✗", "skip": "·"}[state]
        # The star still follows the node's `critical` while whether to wake someone
        #   follows the assertion's `severity`. Deliberately separate: the star is a
        #   human-facing importance hint, severity is the alerting criterion. Tying
        #   display to severity would strip the importance marker from objects that
        #   are critical but whose current assertions only warrant a warning.
        crit = "★" if c.get("critical") else " "
        lines.append(f"{icon}{crit} {c.get('name'):<28} {detail}")
        if state == "red":
            reds.append((c, detail, critical_red))
    print("\n".join(lines))
    if resources is None:          # persist only for the real core declarations; selftest objects must not pollute it
        _write_state(results)
    crit_reds = [(c, d) for c, d, is_crit in reds if is_crit]
    print(f"\n{'✗' if crit_reds else '✓'} doctor: {len(objects)} 对象 · "
          f"{len(reds)} 红(其中 {len(crit_reds)} 关键)")
    if crit_reds and alert:
        msg = "🩺 系统体检告警:\n" + "\n".join(f"✗ {c['name']}: {d}" for c, d in crit_reds)
        ln = os.path.join(REPO, "brain-mcp", "bridge", "housekeeping", "lark_notify.py")
        try:  # list args avoid shell quoting: a msg with quotes or newlines breaks an f-string built command
            subprocess.run(["python3", ln, "send", msg], timeout=30, capture_output=True)
        except Exception:
            pass
    return 1 if crit_reds else 0


def _selftest():
    ok = True

    def chk(n, c, got=None):
        nonlocal ok
        print(("✓" if c else "✗"), n, "" if c or got is None else f" | got: {got!r}")
        ok = ok and c

    # check dispatch: a path to an existing repo file is ok, a missing one is red, declared is skip
    chk("path 命中存在文件 → ok", run_check("path:infra/core/components.yaml")[0] == "ok")
    chk("path 缺失 → red", run_check("path:no/such/file")[0] == "red")
    chk("declared → skip", run_check("declared")[0] == "skip")
    chk("空 check → skip", run_check(None)[0] == "skip")
    chk("未知类型 → skip", run_check("bogus:x")[0] == "skip")

    # ── Self-reference ban (the fork-bomb defence) ───────────────────────────
    # The test must prove it really did not execute, not merely that it returned
    # red: pick a command that would exit 0 if executed and assert it is still red,
    # so red can only come from the refusal.
    st, det = run_check("cmd:python3 brain-mcp/app/snapshot.py --selftest")
    chk("cmd 命中 snapshot 入口 → 拒绝执行(标红)", st == "red" and "拒绝执行" in det, (st, det))
    st, det = run_check("cmd:python3 brain-mcp/app/http/cockpit_routes.py")
    chk("cmd 裸跑 cockpit_routes.py → 拒绝执行", st == "red" and "拒绝执行" in det, (st, det))
    chk("带 --health-selftest 的不被误伤",
        _self_referential("python3 brain-mcp/app/http/cockpit_routes.py --health-selftest") is None)
    chk("普通 cmd 不被误伤", _self_referential("test -f README.md") is None)

    # ── Declaration-level timeout ────────────────────────────────────────────
    t0 = time.time()
    st, _ = run_check("cmd:sleep 5", timeout_s=1)
    chk("timeout_s=1 能掐断 sleep 5(标红且 <3s 返回)",
        st == "red" and time.time() - t0 < 3, f"{time.time() - t0:.1f}s")

    # ── No self-referencing check may appear in the real core declarations ───
    real = infra_api.resources()
    bad = [c.get("name") for c in real
           if str((c.get("doctor") or {}).get("check") or "").startswith("cmd:")
           and _self_referential(str((c.get("doctor") or {}).get("check"))[4:])]
    chk("真 Infra core 无自指 check", not bad, bad)

    # in-memory objects: one critical path-red makes doctor return 1; --no-alert sends nothing
    fixture = [
        {"name": "good", "layer": "data-store", "critical": True, "doctor": {"check": "path:infra/core/components.yaml"}},
        {"name": "bad", "layer": "data-store", "critical": True, "doctor": {"check": "path:no/such"}},
        {"name": "noncrit", "layer": "host", "critical": False, "doctor": {"check": "path:no/such"}},
        {"name": "declared-only", "layer": "data-store", "doctor": {"check": "declared"}},
    ]
    rc = doctor(resources=fixture, alert=False)
    chk("critical red → doctor rc=1", rc == 1)
    # all green (drop the bad one) → rc=0
    fixture = [
        {"name": "good", "layer": "data-store", "critical": True, "doctor": {"check": "path:infra/core/components.yaml"}},
        {"name": "declared-only", "layer": "data-store", "doctor": {"check": "declared"}},
    ]
    chk("无 critical red → doctor rc=0", doctor(resources=fixture, alert=False) == 0)
    print("\n" + ("== doctor selftest PASS ==" if ok else "== doctor selftest FAIL =="))
    return 0 if ok else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(_selftest())
    sys.exit(doctor(alert="--no-alert" not in sys.argv))
