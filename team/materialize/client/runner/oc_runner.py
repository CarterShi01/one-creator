#!/usr/bin/env python3
"""runner/oc_runner.py — `oc run` 的主体(ADR 0094 / docs/briefs/ocgo-runner-spec-and-plan.md)。

手侧 pull runner:循环 `work_next → work_context → ACP 执行 → work_signal`,让 runner
消费 `/do` 落下的 ready DAG。`/next` 永远是人的注意力队列,runner 只是抢先消费
不需要人的卡。**一卡一进程/会话,干完即退**;HITL 优先复用 ACP/Hermes approval/clarify,
并持久投影到 Kanban card event。

只被 `oc run <verb>`(见 `team/materialize/client/oc` 的 `cmd_run`)以
`exec python3 ~/.oc/runner/oc_runner.py "$@"` 调用——所有解析/HTTP/进程管理都在这一侧,
shell 层只做薄转发。`OC_BRAIN` / `OC_TOKEN` 复用 `oc` 既有的解析优先级,由 `cmd_run`
以 env 传入,这里不再另写一份。

W0 范围:骨架 + 配置 + 只通知不起会话的循环 + `install`/`status`。
W1 起补 Hermes ACP driver 与 Kanban HITL 投影;CLI 仅保留为 legacy/debug 插槽。
"""
from __future__ import annotations

import json
import os
import platform
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import yaml  # noqa: E402 — `oc` 的 `_check_pydeps` 已经硬要求 pyyaml,不新增依赖

from mcp_client import McpClient, McpError  # noqa: E402
from drivers import hermes_acp  # noqa: E402
import gateway_client as GW  # noqa: E402
import runlog as RUNLOG  # noqa: E402

OC_DIR = os.path.expanduser("~/.oc")
CONFIG_PATH = os.path.join(OC_DIR, "runner.yaml")
ENV_PATH = os.path.join(OC_DIR, "runner.env")
RUNNER_DIR = os.path.join(OC_DIR, "runner")
STATE_PATH = os.path.join(RUNNER_DIR, "state.json")
SELF_PATH = os.path.abspath(__file__)

DEFAULT_CONFIG = {
    "enabled": False,
    # 项目 → **这台机器上的工作目录**。
    #
    # ★ 2026-08-06:从 `[]`(只是项目名列表)改成 map。它同时表达两件事:
    #   **我服务这些项目** + **它们在这台机器上的哪个目录**。
    #
    # 为什么工作目录必须住在这里、不能从大脑查:registry 里确实有 `local_workdir`
    # (`hermes-home/projects/<slug>/project.yaml`),但那份 registry 在**核心机**上,
    # `one-creator` 的值是 `/one-creator`(容器路径)—— 对另一台机器上的手毫无用处。
    # **项目→目录的映射天生是每台机器本地的。**
    #
    # 兼容:仍接受旧的 list 形态(见 `normalize_projects`),那时 workdir 未知 →
    # 领得到卡但**执行时 blocked**,而不是在错的目录里干。
    "projects": {},
    "engine": "hermes",
    "driver": "hermes-acp",
    "poll": {"idle_seconds": 30, "max_backoff_seconds": 300},
    # `execute` = 领到就干;`notify` = 只提醒不执行(讨论稿的 W0 档,零风险试运行)。
    # ★ 2026-08-06:`notify` 分支本来就在代码里,但**不在默认配置里、`status` 也不显示** ——
    #   于是它对用户不可发现。配置面不许有隐藏键。
    "mode": "execute",
    # 一次轮询最多领几张。**执行是串行的** —— 这个值限的是"一趟从共享队列里拿多少",
    # 不是并行度。同一个人两只手同时在跑时,它决定一只手一次能吃掉多少。
    # ★ 2026-08-06:此前叫 `concurrency`,而它**全仓没有任何一处引用** ——
    #   声明了却没实现的配置比没有更糟:用户改它不会有任何效果,却以为改了。
    "max_cards_per_poll": 1,
    "limits": {"weekly_session_minutes": 600},
    "runlog": {"dir": "~/.oc/runlogs", "keep_days": 30, "push": False},
    "gateway": {
        "url": "",
        "key": "",
        "workspace": "",
        "model": "",
        "provider": "",
        "toolsets": [],
        "observe_seconds": 2,
        "max_run_seconds": 3600,
    },
}

NOT_ENABLED_MSG = "本机 runner 未启用,改 ~/.oc/runner.yaml"
DRIVER_EXECUTOR = {
    "hermes-acp": "hermes",
    "claude-code-acp": "claude-code",
    "codex-acp": "codex",
}
SUPPORTED_DRIVERS = {"hermes-acp"}
FUTURE_DRIVERS = {"claude-code-acp", "codex-acp"}


# ── 配置 ─────────────────────────────────────────────────────────────────────

def normalize_projects(raw):
    """`projects` 归一成 `{slug: workdir|None}`。

    接受三种写法(旧配置不许因为升级而静默失效):
        {"a": "/path", "b": "/path"}   → 原样
        ["a", "b"]                     → {"a": None, "b": None}(领得到,执行时 blocked)
        "a"                            → {"a": None}
    """
    if isinstance(raw, dict):
        return {str(k): (str(v) if v else None) for k, v in raw.items()}
    if isinstance(raw, str):
        return {raw: None} if raw else {}
    if isinstance(raw, (list, tuple)):
        return {str(x): None for x in raw if x}
    return {}


def workdir_for(cfg, project):
    """这张卡该在哪个目录里干。**查不到就是 None,绝不回落。**

    回落到"配置里的第一个项目"或"当前目录"= **在错的项目里改代码**,
    比不干活坏得多。所以调用方拿到 None 一律 blocked 并说清楚。
    """
    got = (cfg.get("projects") or {}).get(str(project or ""))
    return os.path.abspath(os.path.expanduser(got)) if got else None


def load_config(path=CONFIG_PATH):
    """读 `~/.oc/runner.yaml`;缺文件按全默认(`enabled: false`)算——不在这里代写,
    落盘默认值是装机(`apply.sh`)的职责,读配置的函数不该有写盘副作用。"""
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))  # 深拷贝,不共享嵌套 dict
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            loaded = yaml.safe_load(f) or {}
        for k, v in loaded.items():
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
    cfg["projects"] = normalize_projects(cfg.get("projects"))
    return cfg


# ── legacy CLI driver 计费闸 ─────────────────────────────────────────────────

def assert_legacy_cli_env(cfg):
    """ADR 0094 后默认 driver 是 hermes-acp;ANTHROPIC_API_KEY 只对 legacy CLI 路径有意义。"""
    if cfg.get("driver") == "cli" and os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit(
            "✗ 检测到 ANTHROPIC_API_KEY —— legacy CLI driver 可能触发非预期计费。"
            "runner 拒绝启动。请 unset 后重试,或改用 driver: hermes-acp。"
        )


# ── MCP 客户端 / 本地状态 ────────────────────────────────────────────────────

def _load_env_file():
    """`oc run install` 落的 `~/.oc/runner.env`(0600,KEY=VALUE)——systemd/计划任务
    不继承交互 shell 的 env,得有个持久点。当前进程 env 已经有的值优先(不覆盖)。"""
    if not os.path.isfile(ENV_PATH):
        return
    with open(ENV_PATH, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, _, v = line.partition("=")
            os.environ.setdefault(k.strip(), v.strip())


def build_mcp_client():
    _load_env_file()
    base = os.environ.get("OC_BRAIN")
    if not base:
        sys.exit("✗ 没有 OC_BRAIN(脑端点)——先 `oc join` 接入项目,或 `oc run install` 重新装机。")
    token = os.environ.get("OC_TOKEN") or None
    return McpClient(base, token)


def _read_state():
    if os.path.isfile(STATE_PATH):
        try:
            with open(STATE_PATH, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, json.JSONDecodeError):
            pass
    return {"principal": None, "last_poll_at": None, "runs": []}


def _write_state(state):
    os.makedirs(RUNNER_DIR, exist_ok=True)
    tmp = STATE_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    os.replace(tmp, STATE_PATH)


# ── 通知(W0:只通知,不起会话)──────────────────────────────────────────────

def _desktop_notify(title, body):
    """尽力而为的桌面通知;拿不到通知后端就静默跳过——runlog/stdout 才是保底
    (`oc run status` 与终端输出永远够用,桌面弹窗只是锦上添花)。"""
    system = platform.system()
    try:
        if system == "Linux" and _has("notify-send"):
            subprocess.run(["notify-send", title, body], timeout=5, check=False)
        elif system == "Darwin" and _has("osascript"):
            script = f'display notification "{body}" with title "{title}"'
            subprocess.run(["osascript", "-e", script], timeout=5, check=False)
        elif system == "Windows":
            ps = (
                "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, "
                "ContentType = WindowsRuntime] | Out-Null"
            )
            # 尽力而为:多数精简 Windows 环境没装 BurntToast 模块,失败就静默降级到 stdout。
            subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 f'{ps}; Write-Output "{title}: {body}"'],
                timeout=5, check=False,
            )
    except (OSError, subprocess.SubprocessError):
        pass


def _has(cmd):
    from shutil import which
    return which(cmd) is not None


def notify(card, prefix="有一张卡在等你"):
    title = "OC · " + prefix
    body = f"{card.get('id')}: {card.get('title', '')}"
    _desktop_notify(title, body)
    print(f"[oc run] {title} — {body}")


# ── 循环 ─────────────────────────────────────────────────────────────────────

class Backoff:
    def __init__(self, idle_seconds, max_seconds):
        self.idle_seconds = idle_seconds
        self.max_seconds = max_seconds
        self._current = idle_seconds

    def next(self, had_work):
        """有活干过 → 退避重置到基础间隔(活多的时候贴身跟);连续空转 → 指数退避到上限,
        别在空队列上一直打 30s 一次的高频 poll。"""
        if had_work:
            self._current = self.idle_seconds
        else:
            self._current = min(self._current * 2, self.max_seconds)
        return self._current


def _log_response_notes(resp, project):
    """brief §11 的坑:`truncated`/`failed_boards`/`unattributed` 静默出现时会表现成
    "没活了"——一律写出来,别吞。"""
    if resp.get("failed_boards"):
        print(f"[oc run] {project or '(默认项目)'}: 坏板 {resp['failed_boards']}")
    if resp.get("truncated"):
        print(f"[oc run] {project or '(默认项目)'}: {resp.get('truncated_note', '活板数超限,已截断')}")
    if resp.get("unattributed"):
        print(f"[oc run] {project or '(默认项目)'}: {resp.get('unattributed_note', '')}")


def _work_next_args(cfg, project):
    args = {"project": project}
    executor = DRIVER_EXECUTOR.get(cfg.get("driver"))
    if executor:
        args["executor"] = executor
    return args


def _record_run(state, card, outcome):
    usage = _usage(state)
    if outcome.get("duration_seconds"):
        usage["session_seconds"] = float(usage.get("session_seconds") or 0) + float(outcome["duration_seconds"])
    runs = state.setdefault("runs", [])
    runs.append({
        "at": RUNLOG.now_iso(),
        "card": card.get("id"),
        "board": card.get("board"),
        "run_id": card.get("run_id"),
        "sig": outcome.get("sig"),
        "gateway_run_id": outcome.get("gateway_run_id"),
        "runlog": outcome.get("runlog"),
        "reason": outcome.get("reason"),
        "duration_seconds": outcome.get("duration_seconds"),
    })
    del runs[:-20]


def _week_key():
    return time.strftime("%G-W%V", time.gmtime())


def _usage(state):
    usage = state.setdefault("usage", {})
    week = _week_key()
    if usage.get("week") != week:
        usage.clear()
        usage["week"] = week
        usage["session_seconds"] = 0.0
    return usage


def _budget_exceeded(cfg, state):
    limit = ((cfg.get("limits") or {}).get("weekly_session_minutes"))
    try:
        limit_seconds = float(limit) * 60
    except (TypeError, ValueError):
        return False
    if limit_seconds <= 0:
        return True
    return float(_usage(state).get("session_seconds") or 0) >= limit_seconds


def _with_duration(outcome, started_at):
    out = dict(outcome or {})
    out["duration_seconds"] = round(max(0.0, time.time() - started_at), 3)
    return out


def _signal_runner_blocked(mcp, card, reason):
    try:
        mcp.call("kanban_comment", {
            "task_id": card.get("id"),
            "board": card.get("board"),
            "body": "OC_RUNNER_ATTENTION\n%s" % reason,
            "author": "oc-runner",
        })
    except McpError as error:
        print(f"[oc run] runner attention comment 失败:{error}")
    signal = mcp.call("work_signal", {
        "task_id": card.get("id"),
        "run_id": card.get("run_id"),
        "sig": "blocked",
        "reason": reason,
        "board": card.get("board"),
    })
    if isinstance(signal, dict):
        out = dict(signal)
        out.setdefault("sig", "blocked")
        out["reason"] = reason
        return out
    return {"sig": "blocked", "reason": reason}


def _run_card(cfg, mcp, card, project):
    card = dict(card)
    card.setdefault("project", project)
    driver = cfg.get("driver")
    if driver in FUTURE_DRIVERS:
        reason = "runner.driver_future:%s" % driver
        return _signal_runner_blocked(mcp, card, reason)
    if driver not in SUPPORTED_DRIVERS:
        reason = "runner.driver_unsupported:%s" % (driver or "(missing)")
        return _signal_runner_blocked(mcp, card, reason)
    # ★ 执行落点由**卡**决定,不由执行体决定(2026-08-06)。
    #   卡自带 `project`(brain 侧从 board → WorkItem → project_ref 接上),
    #   这里查它在**这台机器**上的目录。查不到就 blocked ——
    #   **在错的项目目录里改代码,比不干活坏得多。**
    workdir = workdir_for(cfg, card.get("project"))
    if not workdir:
        return _signal_runner_blocked(
            mcp, card, "runner.no_workdir:%s" % (card.get("project") or "(卡未带项目)"))
    if not os.path.isdir(workdir):
        return _signal_runner_blocked(mcp, card, "runner.workdir_missing:%s" % workdir)
    card["workdir"] = workdir
    try:
        context = mcp.call("work_context", {"task_id": card.get("id"), "board": card.get("board")})
        return hermes_acp.run(card, context, cfg, mcp)
    except hermes_acp.DriverUnavailable as error:
        return _signal_runner_blocked(mcp, card, "runner.driver_unavailable:%s" % error)
    except GW.GatewayError as error:
        return _signal_runner_blocked(mcp, card, "runner.gateway_%s:%s" % (error.code, error))
    except McpError as error:
        print(f"[oc run] MCP 失败:{error}")
        return {"sig": "failed", "reason": str(error)}
    except Exception as error:  # noqa: BLE001
        return _signal_runner_blocked(mcp, card, "runner.failed:%s" % type(error).__name__)


def loop(cfg, mcp, *, once=False):
    """Poll work and execute cards when a supported driver is configured."""
    if not cfg["projects"]:
        print("[oc run] 未在 ~/.oc/runner.yaml 配置任何 project —— 不会领取任何卡。")
    backoff = Backoff(cfg["poll"]["idle_seconds"], cfg["poll"]["max_backoff_seconds"])
    seen = set()
    state = _read_state()
    state["runner"] = {
        "driver": cfg.get("driver"),
        "engine": cfg.get("engine"),
        "executor": DRIVER_EXECUTOR.get(cfg.get("driver")),
        "supported": cfg.get("driver") in SUPPORTED_DRIVERS,
        "gateway_configured": GW.configured(cfg) if cfg.get("driver") == "hermes-acp" else None,
    }
    _usage(state)
    while True:
        had_work = False
        for project in cfg["projects"]:
            try:
                resp = mcp.call("work_next", _work_next_args(cfg, project))
            except McpError as e:
                print(f"[oc run] work_next({project}) 失败:{e}")
                continue
            _log_response_notes(resp, project)
            if resp.get("principal"):
                state["principal"] = resp["principal"]
            # ★ 预算限的是**执行**,不是通知 —— 通知本来就该把在等的全说出来
            #   (只报一张会让人以为只有一张,那是漏报)。
            budget = max(1, int(cfg.get("max_cards_per_poll") or 1))
            executed = 0
            for card in resp.get("awaiting") or []:
                key = (card.get("id"), card.get("run_id"))
                if key in seen:
                    continue
                seen.add(key)
                had_work = True
                if cfg.get("mode") == "notify" or not cfg.get("driver"):
                    # W0 档:只提醒,不起任何执行。零风险试运行用。
                    notify(card)
                    continue
                if executed >= budget:
                    continue          # 这一趟的执行额度用完了,下一轮再领
                executed += 1
                if _budget_exceeded(cfg, state):
                    reason = "runner.budget_exceeded:weekly_session_minutes=%s" % (
                        (cfg.get("limits") or {}).get("weekly_session_minutes"))
                    outcome = _signal_runner_blocked(mcp, dict(card, project=project), reason)
                    _record_run(state, card, outcome if isinstance(outcome, dict) else {"sig": "blocked"})
                    continue
                print(f"[oc run] 执行 {card.get('board')}/{card.get('id')} via {cfg.get('driver')}")
                started_at = time.time()
                outcome = _with_duration(_run_card(cfg, mcp, card, project), started_at)
                _record_run(state, card, outcome if isinstance(outcome, dict) else {"sig": "unknown"})
                print(f"[oc run] {card.get('id')} → {(outcome or {}).get('sig')}")
        state["last_poll_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        state["runner"]["last_seen"] = state["last_poll_at"]
        _write_state(state)
        runlog_cfg = cfg.get("runlog") or DEFAULT_CONFIG["runlog"]
        RUNLOG.prune(runlog_cfg.get("dir") or DEFAULT_CONFIG["runlog"]["dir"],
                     runlog_cfg.get("keep_days", DEFAULT_CONFIG["runlog"]["keep_days"]))
        if once:
            return {"had_work": had_work, "state": state}
        time.sleep(backoff.next(had_work))


# ── 动词 ─────────────────────────────────────────────────────────────────────

def cmd_start(_args):
    cfg = load_config()
    if not cfg["enabled"]:
        print(NOT_ENABLED_MSG)
        return 0
    assert_legacy_cli_env(cfg)
    mcp = build_mcp_client()
    loop(cfg, mcp)
    return 0  # pragma: no cover — loop() 是无限循环,正常不会走到这


def cmd_once(_args):
    cfg = load_config()
    if not cfg["enabled"]:
        print(NOT_ENABLED_MSG)
        return 0
    assert_legacy_cli_env(cfg)
    mcp = build_mcp_client()
    result = loop(cfg, mcp, once=True)
    print("had_work: %s" % bool(result.get("had_work")))
    return 0


def _systemd_unit_text():
    tpl_path = os.path.join(os.path.dirname(SELF_PATH), "service", "oc-run.service")
    with open(tpl_path, encoding="utf-8") as f:
        return f.read()


def _install_systemd():
    unit_dir = os.path.expanduser("~/.config/systemd/user")
    os.makedirs(unit_dir, exist_ok=True)
    unit_path = os.path.join(unit_dir, "oc-run.service")
    with open(unit_path, "w", encoding="utf-8") as f:
        f.write(_systemd_unit_text())
    print(f"· 已写 {unit_path}")
    if not _has("systemctl"):
        print("⚠ 没有 systemctl——手动确认你的 init 系统能跑 systemd user unit,或改用 `oc run start` 前台跑。")
        return
    for cmd in (["systemctl", "--user", "daemon-reload"],
                ["systemctl", "--user", "enable", "--now", "oc-run.service"]):
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            print(f"⚠ {' '.join(cmd)} 失败:{r.stderr.strip()}")
    print("✅ systemd user unit 已装并 enable(默认 enabled:false,不会真的领卡——去改 ~/.oc/runner.yaml)。")


def _install_windows():
    """Windows 计划任务——用一个小 launcher 脚本包一层(Task Scheduler 没有
    `EnvironmentFile=` 这种一等公民,得靠 launcher 自己 source env 文件)。"""
    launcher_path = os.path.join(RUNNER_DIR, "run.ps1")
    launcher = (
        "# oc run 的 Windows launcher —— 由 `oc run install` 生成,source runner.env 后拉起 python。\n"
        "Get-Content \"$env:USERPROFILE\\.oc\\runner.env\" -ErrorAction SilentlyContinue | ForEach-Object {\n"
        "  if ($_ -match '^([^#=]+)=(.*)$') { Set-Item -Path \"env:$($Matches[1])\" -Value $Matches[2] }\n"
        "}\n"
        "python \"$env:USERPROFILE\\.oc\\runner\\oc_runner.py\" start\n"
    )
    os.makedirs(RUNNER_DIR, exist_ok=True)
    with open(launcher_path, "w", encoding="utf-8") as f:
        f.write(launcher)
    print(f"· 已写 {launcher_path}")
    if not _has("schtasks"):
        print("⚠ 没有 schtasks——非 Windows 环境?手动确认。")
        return
    task_name = "OC-Run"
    cmd = [
        "schtasks", "/Create", "/TN", task_name, "/SC", "ONLOGON",
        "/TR", f"powershell -NoProfile -ExecutionPolicy Bypass -File \"{launcher_path}\"",
        "/RL", "LIMITED", "/F",
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(f"⚠ 计划任务创建失败:{r.stderr.strip()}")
        print(f"  手动导入模板:{os.path.join(os.path.dirname(SELF_PATH), 'service', 'oc-run-task.xml')}")
    else:
        print(f"✅ 计划任务 {task_name} 已装(登录时启动;默认 enabled:false,不会真的领卡)。")


def _persist_env():
    """把当前 shell 已解析好的 OC_BRAIN/OC_TOKEN/OC_HAND 快照进 `~/.oc/runner.env`——
    systemd/计划任务没有交互 shell 的 env,得有个持久点供以后每次开机读。0600:装的是准入 token。"""
    os.makedirs(OC_DIR, exist_ok=True)
    lines = []
    for key in ("OC_BRAIN", "OC_TOKEN", "OC_HAND"):
        val = os.environ.get(key)
        if val:
            lines.append(f"{key}={val}")
    if not lines:
        print("⚠ 当前 env 里没有 OC_BRAIN/OC_TOKEN——`oc run install` 最好在刚 `oc join` 过的同一个 shell 里跑。")
        return
    with open(ENV_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    os.chmod(ENV_PATH, 0o600)
    print(f"· 已存 {ENV_PATH}(0600)")


def _write_default_config_if_missing():
    if os.path.isfile(CONFIG_PATH):
        return
    os.makedirs(OC_DIR, exist_ok=True)
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        yaml.safe_dump(DEFAULT_CONFIG, f, allow_unicode=True, sort_keys=False)
    print(f"· 已写默认配置 {CONFIG_PATH}(enabled: false)")


def cmd_install(_args):
    _write_default_config_if_missing()
    _persist_env()
    if platform.system() == "Windows":
        _install_windows()
    else:
        _install_systemd()
    return 0


def cmd_status(_args):
    cfg = load_config()
    state = _read_state()
    print("== oc run status ==")
    print(f"  enabled: {cfg['enabled']}")
    if cfg["projects"]:
        for _slug, _dir in sorted(cfg["projects"].items()):
            print(f"  project: {_slug} → {_dir or '⚠ 未配 workdir(领得到但执行会 blocked)'}")
    else:
        print("  projects: (未配置 —— 不会领取任何卡)")
    print(f"  mode: {cfg['mode']}  max_cards_per_poll: {cfg['max_cards_per_poll']}")
    print(f"  engine: {cfg['engine']}  driver: {cfg['driver']}")
    if cfg.get("driver") == "hermes-acp":
        print(f"  gateway: {'configured' if GW.configured(cfg) else 'missing'}")
    elif cfg.get("driver") in FUTURE_DRIVERS:
        print("  driver_status: future-slot (installed, not runnable yet)")
    elif cfg.get("driver") not in SUPPORTED_DRIVERS:
        print("  driver_status: unsupported")
    usage = _usage(state)
    print(f"  usage: {usage.get('week')} {round(float(usage.get('session_seconds') or 0) / 60, 2)}min/"
          f"{(cfg.get('limits') or {}).get('weekly_session_minutes')}min")
    print(f"  principal: {state.get('principal') or '(还没成功轮询过,未知)'}")
    print(f"  last_poll_at: {state.get('last_poll_at') or '(从未轮询)'}")
    runs = state.get("runs") or []
    print(f"  最近 {min(5, len(runs))} 个 run:" if runs else "  最近的 run:(还没有,W1 起才会产生)")
    for r in runs[-5:]:
        print(f"    · {r}")
    return 0


def cmd_logs(args):
    cfg = load_config()
    runlog_dir = os.path.expanduser(cfg["runlog"]["dir"])
    if not os.path.isdir(runlog_dir) or not os.listdir(runlog_dir):
        print(f"(runlog 目录 {runlog_dir} 还是空的——W1 起 Hermes ACP driver 落地后才会有内容)")
        return 0
    entries = sorted(os.listdir(runlog_dir))
    if "--push" in args:
        print("⚠ --push 尚未实现(W4:额度闸 + logs push)。")
        return 1
    for e in entries[-5:]:
        print(e)
    return 0


VERBS = {"start": cmd_start, "once": cmd_once, "install": cmd_install, "status": cmd_status, "logs": cmd_logs}


def main(argv):
    if not argv or argv[0] not in VERBS:
        print("用法:oc run <start|once|install|status|logs> [...]", file=sys.stderr)
        return 2
    return VERBS[argv[0]](argv[1:]) or 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
