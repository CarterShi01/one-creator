#!/usr/bin/env python3
"""doctor.py — 系统漂移体检。对照 Infra core 声明查现实，红灯写 Message inbox。

data-driven: 检查逻辑由 Machine、legacy placement 和 Deployed Unit 的 `doctor.check` 驱动。
Phase 0 的 gateway 停摆 9 天,在此设计下 = doctor 首日一行红。

check 类型:
  container:<name>  host-cron:<pat>  gateway:<profile>  backup-age:<dir>:<小时>
  port:<host>:<port>  path:<相对路径>  storage:cutover  declared(只声明不检)

用法:
    python3 ops/observe/doctor.py            # 体检并协调 Message
    python3 ops/observe/doctor.py --no-alert # 兼容旧 cron；行为同上
    python3 ops/observe/doctor.py --selftest # 离线红绿例(不碰真环境)
只读:doctor 报告漂移,绝不自动修(修是人/runbook 的事;自动修=又一个可能坏的执行面)。
"""
import datetime, json, os, re, sys, subprocess, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))   # ops/observe/ → 仓库根
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from oc_app.modules.operations.adapters.declarations import (         # noqa: E402
    OperationsDeclarationRepository, parse_probe, render_probe)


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


BACKUP_RECEIPT = os.path.join(".git", "oc-backup-last-success.json")


def _git_output(path, *args):
    try:
        done = subprocess.run(["git", "-C", path, *args], capture_output=True,
                              text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def _backup_timestamp(path):
    """Return (timestamp, evidence, error) for the latest successful backup.

    New backup jobs leave a content-free receipt only after the remote ref has been
    verified. Repositories not migrated to that contract retain the old commit-time
    fallback. An existing but invalid/stale receipt never falls back: doing so could
    turn an unpushed local commit into a green backup check.
    """
    receipt = os.path.join(path, BACKUP_RECEIPT)
    if os.path.exists(receipt):
        try:
            with open(receipt, encoding="utf-8") as stream:
                payload = json.load(stream)
            head = _git_output(path, "rev-parse", "HEAD")
            branch = _git_output(path, "symbolic-ref", "--quiet", "--short", "HEAD")
            if payload.get("schema") != 1:
                return None, None, "同步回执 schema 无效"
            if not head or not branch:
                return None, None, "无法读取当前 Git HEAD/分支"
            if payload.get("head") != head or payload.get("branch") != branch:
                return None, None, "同步回执与当前 Git HEAD/分支不一致"
            timestamp = float(payload["remote_verified_at"])
            if timestamp <= 0 or timestamp > time.time() + 300:
                return None, None, "同步回执时间无效"
            return timestamp, "远端同步", None
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
            return None, None, "同步回执损坏"

    out = _git_output(path, "log", "-1", "--format=%ct")
    if not out:
        return None, None, "无 git 或无 commit"
    try:
        return float(out), "备份(commit 兼容模式)", None
    except ValueError:
        return None, None, "commit 时间无效"


def check_backup_age(spec):
    d, max_h = spec.rsplit(":", 1)
    path = os.path.join(REPO, d)
    timestamp, evidence, error = _backup_timestamp(path)
    if error:
        return False, f"{d} {error}"
    age_h = (time.time() - timestamp) / 3600
    ok = age_h <= float(max_h)
    return ok, f"{d} {evidence} {age_h:.1f}h 前(阈 {max_h}h)"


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


# ── 体检结果落盘 ────────────────────────────────────────────────────────────────
#
# 为什么要落盘:座舱快照的 health 源**不该在 HTTP 请求路径上跑这 38 个 check**
# (12 次 `docker ps` + 一次 `docker exec` 钻进别的容器,最坏 38×timeout)。
# doctor 本来就要跑(cron),让它顺手把结果写下来,快照改成**读**这份结果 = 一次跑、两处用。
#
# 这同时把 2026-07-27 那个递归**从结构上**消灭掉:快照不再调用 doctor,
# 那条 snapshot → doctor → snapshot 的环就不存在了,而不是靠一条字符串断言拦着。
STATE_PATH = os.path.join(REPO, "ops", ".state", "health.json")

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


def _reconcile_message_components(resources, results, observed_at):
    """Bind the Operations producer in composition; Doctor never supplies type policy."""
    from oc_app.bootstrap.storage import configure_storage  # noqa: E402
    from oc_app.modules.account.adapters import users as account_users  # noqa: E402
    from oc_app.modules.account.adapters.sql_store import AccountStore  # noqa: E402
    from oc_app.modules.message import (  # noqa: E402
        BoundMessageSink, MessageActor, MessageApplication, ObjectDbMessageRepository,
    )
    from oc_app.modules.operations.messages import OperationsMessages  # noqa: E402

    clock = lambda: observed_at
    _, runtime = configure_storage()
    accounts = AccountStore(factory=runtime.relational).adapter(account_users)
    def owner_ref():
        owners = [row for row in accounts.list_users().get("users", [])
                  if row.get("role") == "owner" and row.get("status") == "active"]
        if len(owners) != 1:
            raise RuntimeError("Operations Message producer requires one active owner")
        return "principal://" + str(owners[0]["id"])
    application = MessageApplication(
        ObjectDbMessageRepository(factory=runtime.relational),
        actor=lambda: MessageActor("operations-doctor"), clock=clock,
        principal_exists=lambda ref: bool(
            ref.startswith("principal://")
            and (row := accounts.get(ref.removeprefix("principal://")))
            and row.get("status") == "active"
        ),
    )
    sink = BoundMessageSink(application, "operations.health", owner_ref, clock)
    return OperationsMessages(sink).reconcile_components(
        resources, results, observed_at=observed_at,
    )


def check_cmd(shell, timeout=10):
    rc, _ = _sh(f"cd '{REPO}' && " + shell, timeout=timeout)   # 钉 repo 根:cmd 检查可用 repo 相对路径(cron 从哪跑都一样)
    return (rc == 0), f"`{shell}` {'rc=0' if rc == 0 else 'rc≠ 0'}"


# ★ 自指禁令 —— doctor **不允许**跑任何会构建 snapshot 的东西。
#
# 2026-07-27 真实事故:`cockpit-data-endpoint` 的 check 曾裸跑快照入口，
# `snapshot.build()` → `health.components()` → `doctor.run_check()` → 再跑一遍它。
# 回到起点 = fork bomb。现场打到 **1763 PIDs / 5.44GiB / 159% CPU**。
#
# 为什么是黑名单而不是"修那一条":当时 system.yaml 里的**注释已经写对了**
# ("探针只碰 /cockpit/health、不测 snapshot 构建本身"),错的是底下那行命令 ——
# 意图对、实现偏了。靠人读注释拦不住这类错,得让它跑不起来。
SNAPSHOT_ENTRYPOINTS = (
    "/v1/snapshot",
)


def _self_referential(shell):
    """这条 cmd 会不会又跑回 snapshot。命中则拒绝执行。"""
    s = str(shell)
    for ep in SNAPSHOT_ENTRYPOINTS:
        if ep in s:
            return f"命中 snapshot 入口 {ep}"
    return None


def run_check(check, timeout_s=None):
    """→ (state, detail):state ∈ ok|red|skip。

    `timeout_s`:来自 Infra core 的**声明级**超时。不写则用 `_sh` 的 10s 默认。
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
        "port": check_port, "path": check_path, "storage": check_storage,
    }
    fn = dispatch.get(kind)
    if not fn:
        return "skip", f"未知 check 类型 {kind}"
    ok, detail = fn(arg)
    return ("ok" if ok else "red"), detail


def _expectations_for(c, by_target):
    """一个对象身上的断言。

    真跑时对象带 `ref`(`resources()` 一定会设),按 ref 查断言表;
    `_selftest` 传的是内存对象、没有 ref,**退回读它自己的 `doctor` 字段** ——
    那条老路仍然逐字节等价(`expectations()` 的派生就是照它写的)。
    """
    ref = c.get("ref")
    if ref:
        return by_target.get(ref, [])
    probe = parse_probe((c.get("doctor") or {}).get("check"),
                                  (c.get("doctor") or {}).get("timeout_s"))
    if probe is None:
        return []
    return [{"name": "%s-check" % c.get("name"), "asserts": ref or "", "probe": probe,
             "severity": "critical" if c.get("critical") else "warn", "source": "derived"}]


def evaluate(items):
    """跑一个对象的 0..n 条断言 → 聚合结果 + **每条断言的明细**。

        {"state", "detail", "critical_red", "freshness_hours", "expectations": [...]}

    **对象的状态 = 它全部断言里最坏的那条。** 这是"一个节点多条检查"的直接后果:
    两条断言一绿一红,对象就是红的 —— 绿的那条不该把红的盖住。

    ⚠️ **`expectations` 明细是给座舱的,不是装饰。** 只给聚合后的 `detail`,
    两条断言就会被拼成一条长字符串塞进表格一格里;人看不出"哪一条红了",
    而那正是决定去修什么的信息。

    ⚠️ **本函数是 `doctor` 与 `infra_view` 的唯一共同入口。** 两边各写一份的后果
    已经发生过:`infra_view._atom(live=True)` 曾直接读节点的 `doctor.check`,
    于是**声明的断言对 CLI 视图完全不可见**,而座舱走的落盘路已经是新行为 —— 同一份
    声明,两条路两个答案。
    """
    if not items:
        return {"state": "skip", "detail": "只声明(不检)", "critical_red": False,
                "freshness_hours": None, "expectations": []}
    states, details, critical_red, rows, fresh = [], [], False, [], None
    for item in items:
        probe = item["probe"]
        check = render_probe(probe)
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
    declarations = OperationsDeclarationRepository()
    objects = resources if resources is not None else declarations.resources()
    by_target = declarations.expectations_by_target()
    reds, lines, results = [], [], {}
    for c in objects:
        got = evaluate(_expectations_for(c, by_target))
        state, detail, critical_red = got["state"], got["detail"], got["critical_red"]
        results[str(c.get("name"))] = {
            "state": state, "detail": detail,
            # 座舱的 infra 产能视角要这个度量。写在这 = 它不用再自己跑一遍 check。
            "freshness_hours": got["freshness_hours"],
            # ★ 每条断言的明细。**附加键** —— `adapters/health.py:91` 只读
            #   `state`/`detail`,多一个键不影响它;而座舱要靠它显示"哪一条红了"。
            "expectations": got["expectations"],
        }
        icon = {"ok": "✓", "red": "✗", "skip": "·"}[state]
        # ★ 星号仍看**节点的 `critical`**(显示语义零变化),而**要不要叫醒人**改看
        #   断言的 `severity`。两者分开是刻意的:星号是给人看的重要度提示,
        #   severity 是告警判据 —— 把显示跟着 severity 走会让 `kanban-db` 这类
        #   「节点关键、但现有断言只够 warn」的对象在列表里**失去重要度标记**。
        crit = "★" if c.get("critical") else " "
        lines.append(f"{icon}{crit} {c.get('name'):<28} {detail}")
        if state == "red":
            reds.append((c, detail, critical_red))
    print("\n".join(lines))
    if resources is None:          # 只有跑真 core 声明才落盘(selftest 内存对象不该污染)
        _write_state(results)
        observed_at = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
        reconciled = _reconcile_message_components(objects, results, observed_at)
        print(f"Founder inbox: +{reconciled['published']} / -{reconciled['resolved']}")
    crit_reds = [(c, d) for c, d, is_crit in reds if is_crit]
    print(f"\n{'✗' if crit_reds else '✓'} doctor: {len(objects)} 对象 · "
          f"{len(reds)} 红(其中 {len(crit_reds)} 关键)")
    return 1 if crit_reds else 0


def _selftest():
    ok = True

    def chk(n, c, got=None):
        nonlocal ok
        print(("✓" if c else "✗"), n, "" if c or got is None else f" | got: {got!r}")
        ok = ok and c

    # check 分发:path 检真实存在的仓库文件 = ok;不存在 = red;declared = skip
    chk("path 命中存在文件 → ok", run_check("path:oc_app/modules/operations/adapters/declaration_data/core/deployed_units.yaml")[0] == "ok")
    chk("path 缺失 → red", run_check("path:no/such/file")[0] == "red")
    chk("declared → skip", run_check("declared")[0] == "skip")
    chk("空 check → skip", run_check(None)[0] == "skip")
    chk("未知类型 → skip", run_check("bogus:x")[0] == "skip")

    # backup-age 的新鲜度来自「已验证远端」回执,不是最后一次内容 commit。
    with tempfile.TemporaryDirectory() as td:
        subprocess.run(["git", "-C", td, "init", "-q"], check=True)
        subprocess.run(["git", "-C", td, "config", "user.name", "doctor-selftest"], check=True)
        subprocess.run(["git", "-C", td, "config", "user.email", "doctor@selftest.local"], check=True)
        subprocess.run(["git", "-C", td, "commit", "-q", "--allow-empty", "-m", "fixture"], check=True)
        head = _git_output(td, "rev-parse", "HEAD")
        branch = _git_output(td, "symbolic-ref", "--quiet", "--short", "HEAD")
        receipt = os.path.join(td, BACKUP_RECEIPT)
        with open(receipt, "w", encoding="utf-8") as stream:
            json.dump({"schema": 1, "branch": branch, "head": head,
                       "remote_verified_at": time.time()}, stream)
        stamp, evidence, error = _backup_timestamp(td)
        chk("backup receipt 匹配 HEAD/分支 → 采用远端同步时间",
            error is None and evidence == "远端同步" and time.time() - stamp < 5,
            (stamp, evidence, error))
        with open(receipt, "w", encoding="utf-8") as stream:
            json.dump({"schema": 1, "branch": branch, "head": "0" * 40,
                       "remote_verified_at": time.time()}, stream)
        stamp, evidence, error = _backup_timestamp(td)
        chk("backup receipt 与 HEAD 不一致 → 标红且不退回 commit 时间",
            stamp is None and "不一致" in str(error), (stamp, evidence, error))

    # ── 自指禁令(2026-07-27 fork bomb 的防线)────────────────────────────────
    # 判据要**证明它真的没执行**,而不只是返回 red:所以挑一条"若执行必 rc=0"的命令,
    # 断言它照样是 red —— red 只可能来自拒绝,不可能来自执行结果。
    st, det = run_check("cmd:curl -fsS http://127.0.0.1:8932/v1/snapshot")
    chk("cmd 命中 snapshot HTTP 入口 → 拒绝执行", st == "red" and "拒绝执行" in det, (st, det))
    chk("普通 cmd 不被误伤", _self_referential("test -f README.md") is None)

    # ── 声明级 timeout ────────────────────────────────────────────────────────
    t0 = time.time()
    st, _ = run_check("cmd:sleep 5", timeout_s=1)
    chk("timeout_s=1 能掐断 sleep 5(标红且 <3s 返回)",
        st == "red" and time.time() - t0 < 3, f"{time.time() - t0:.1f}s")

    # ── 最坏优先聚合(从 selftest_expectations 搬来:测的是聚合器,不是声明)──
    green = {"name": "g", "probe": {"kind": "cmd", "args": ["true"]}, "severity": "warn"}
    red = {"name": "r", "probe": {"kind": "cmd", "args": ["false"]}, "severity": "warn"}
    chk("一绿一红 ⇒ 对象红", evaluate([green, red])["state"] == "red")
    chk("全绿 ⇒ 绿", evaluate([green])["state"] == "ok")
    chk("零断言 ⇒ skip(不是绿)", evaluate([])["state"] == "skip")
    chk("warn 级的红**不**叫醒人", evaluate([red])["critical_red"] is False)
    chk("critical 级的红叫醒人",
        evaluate([dict(red, severity="critical")])["critical_red"] is True)
    got = evaluate([green, red])
    chk("两条断言 ⇒ 明细逐条给出(聚合成一句话人就看不出哪条红了)",
        [e["name"] for e in got["expectations"]] == ["g", "r"], got["expectations"])
    chk("零断言 ⇒ 明细为空", evaluate([])["expectations"] == [])

    # ── 真 core 声明里不许出现自指 check ────────────────────────────────────
    real = OperationsDeclarationRepository().resources()
    bad = [c.get("name") for c in real
           if str((c.get("doctor") or {}).get("check") or "").startswith("cmd:")
           and _self_referential(str((c.get("doctor") or {}).get("check"))[4:])]
    chk("真 Infra core 无自指 check", not bad, bad)

    # 内存对象:一个 critical path-red → doctor 返回 1;--no-alert 不发
    fixture = [
        {"name": "good", "layer": "data-store", "critical": True, "doctor": {"check": "path:oc_app/modules/operations/adapters/declaration_data/core/deployed_units.yaml"}},
        {"name": "bad", "layer": "data-store", "critical": True, "doctor": {"check": "path:no/such"}},
        {"name": "noncrit", "layer": "host", "critical": False, "doctor": {"check": "path:no/such"}},
        {"name": "declared-only", "layer": "data-store", "doctor": {"check": "declared"}},
    ]
    rc = doctor(resources=fixture, alert=False)
    chk("critical red → doctor rc=1", rc == 1)
    # 全绿(把 bad 去掉)→ rc=0
    fixture = [
        {"name": "good", "layer": "data-store", "critical": True, "doctor": {"check": "path:oc_app/modules/operations/adapters/declaration_data/core/deployed_units.yaml"}},
        {"name": "declared-only", "layer": "data-store", "doctor": {"check": "declared"}},
    ]
    chk("无 critical red → doctor rc=0", doctor(resources=fixture, alert=False) == 0)
    print("\n" + ("== doctor selftest PASS ==" if ok else "== doctor selftest FAIL =="))
    return 0 if ok else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(_selftest())
    sys.exit(doctor(alert="--no-alert" not in sys.argv))
