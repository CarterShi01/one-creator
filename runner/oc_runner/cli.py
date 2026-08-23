#!/usr/bin/env python3
"""oc_runner/cli.py — `oc run` 的主体(ADR 0094 / docs/briefs/ocgo-runner-spec-and-plan.md)。

手侧 pull runner:循环 `next-work → card-context → ACP 执行 → complete-card/block-card`,让 runner
消费 `/do` 落下的 ready DAG。`/next` 永远是人的注意力队列,runner 只是抢先消费
不需要人的卡。**一卡一进程/会话,干完即退**;HITL 优先复用 ACP/Hermes approval/clarify,
并持久投影到 Kanban card event。

只被 `oc run <verb>`(见 `distribution/cli/oc` 的 `cmd_run`)以
`exec python3 ~/.oc/runner/oc_runner.py "$@"` 调用——所有解析/HTTP/进程管理都在这一侧,
shell 层只做薄转发。`OC_APP_MCP_URL` / `OC_TOKEN` 由 `cmd_run`
以 env 传入,这里不再另写一份。

当前范围:默认关闭的配置/安装面、服务端自动门禁、有界Supervisor、续租/取消、
durable checkpoint/HITL恢复、worktree隔离，以及Hermes/CC/Codex ACP-Gateway Driver。
"""
from __future__ import annotations

import json
import os
import platform
import secrets
import subprocess
import sys
import time

import yaml  # noqa: E402 — `oc` 的 `_check_pydeps` 已经硬要求 pyyaml,不新增依赖

from .mcp_client import McpClient, McpError
from .driver import DriverUnavailable
from . import registry as DRIVER_REGISTRY
from . import gateway_client as GW
from . import runlog as RUNLOG
from .supervisor import Supervisor
from .workspace import WorkspaceManager
from . import hitl as HITL
from . import tool_policy as TOOL_POLICY
from . import execution as EXECUTION

OC_DIR = os.path.abspath(os.path.expanduser(os.environ.get("OC_HOME") or "~/.oc"))
CONFIG_PATH = os.path.abspath(os.path.expanduser(
    os.environ.get("OC_RUNNER_CONFIG") or os.path.join(OC_DIR, "runner.yaml")))
ENV_PATH = os.path.abspath(os.path.expanduser(
    os.environ.get("OC_RUNNER_ENV") or os.path.join(OC_DIR, "runner.env")))
RUNNER_DIR = os.path.join(OC_DIR, "runner")
STATE_PATH = os.path.abspath(os.path.expanduser(
    os.environ.get("OC_RUNNER_STATE_PATH") or os.path.join(RUNNER_DIR, "state.json")))
RUNNER_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DEFAULT_CONFIG = {
    "version": 2,
    "enabled": False,
    # Stable process identity is sent with automated claims for audit/recovery.
    # Empty means derive ``<hostname>:<OC_HAND>``; set it explicitly when a
    # machine image may change hostnames. ``hand_ref`` is the optional infra
    # hand identity used by WorkItem execution_policy.allowed_hand_refs.
    "runner_id": "",
    "hand_ref": "",
    # 项目 → **这台机器上的工作目录**。
    #
    # ★ 2026-08-06:从 `[]`(只是项目名列表)改成 map。它同时表达两件事:
    #   **我服务这些项目** + **它们在这台机器上的哪个目录**。
    #
    # 为什么工作目录必须住在这里、不能从大脑查:registry 里确实有 `local_workdir`
    # （Storage `project.registry`），但那份 registry 在**核心机**上，
    # `one-creator` 的值是 `/one-creator`(容器路径)—— 对另一台机器上的手毫无用处。
    # **项目→目录的映射天生是每台机器本地的。**
    #
    # 兼容:仍接受旧的 list 形态(见 `normalize_projects`),那时 workdir 未知 →
    # 领得到卡但**执行时 blocked**,而不是在错的目录里干。
    "projects": {},
    "engine": "hermes",
    "driver": "hermes-acp",
    "poll": {"idle_seconds": 30, "max_backoff_seconds": 300, "wake_seconds": 5},
    # `execute` = 领到就干;`notify` = 只提醒不执行(讨论稿的 W0 档,零风险试运行)。
    # ★ 2026-08-06:`notify` 分支本来就在代码里,但**不在默认配置里、`status` 也不显示** ——
    #   于是它对用户不可发现。配置面不许有隐藏键。
    "mode": "execute",
    # 一次轮询的额外批量上限；实际领取数还会被 Supervisor 的全局/
    # per-project 空闲 slot 进一步收窄。它不再冒充并发度，真实并发在 workers 中。
    "max_cards_per_poll": 1,
    "workers": {
        "global": 2,
        "per_project": 1,
        "lease_renew_seconds": 300,
        "cancel_check_seconds": 10,
        "shutdown_grace_seconds": 30,
    },
    "workspace": {
        "isolation": "worktree",
        "root": "~/.oc/workspaces",
        "allow_dirty_source": False,
        "allow_shared": False,
    },
    "limits": {"weekly_session_minutes": 600, "max_pending_human": 10},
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
    # Vendor lanes are installed but fail closed until the user explicitly
    # points them at an ACP/Gateway adapter on a machine with that official
    # CLI's login state. Credentials remain on that machine.
    "drivers": {
        "claude-code-acp": {
            "enabled": False, "transport": "gateway-v1", "gateway": {"url": ""}},
        "codex-acp": {
            "enabled": False, "transport": "gateway-v1", "gateway": {"url": ""}},
        "claude-code-print": {
            "enabled": False, "transport": "process-json-v1", "binary": "claude",
            "permission_mode": "dontAsk", "allowed_tools": [],
            "use_assignee_agent": False, "allow_api_key": False},
        "codex-exec": {
            "enabled": False, "transport": "process-json-v1", "binary": "codex",
            "sandbox": "workspace-write", "profile": "", "approve_for_me": False,
            "allow_api_key": False},
    },
}

NOT_ENABLED_MSG = "本机 runner 未启用,改 ~/.oc/runner.yaml"
DRIVER_EXECUTOR = DRIVER_REGISTRY.executors()
SUPPORTED_DRIVERS = DRIVER_REGISTRY.runnable_names()
FUTURE_DRIVERS = DRIVER_REGISTRY.future_names()


# ── 配置 ─────────────────────────────────────────────────────────────────────

def normalize_projects(raw):
    """`projects` 归一成 `{slug: workdir|None}`。

    接受三种写法(旧配置不许因为升级而静默失效):
        {"a": "/path", "b": "/path"}   → 原样
        ["a", "b"]                     → {"a": None, "b": None}(领得到,执行时 blocked)
        "a"                            → {"a": None}
    """
    if isinstance(raw, dict):
        out = {}
        for key, value in raw.items():
            if isinstance(value, dict):
                item = dict(value)
                item["workdir"] = str(item.get("workdir")) if item.get("workdir") else None
                out[str(key)] = item
            else:
                out[str(key)] = str(value) if value else None
        return out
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
    if isinstance(got, dict):
        got = got.get("workdir")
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
    # The Runner consumes the native Contexture application surface directly.
    base = os.environ.get("OC_APP_MCP_URL")
    if not base:
        sys.exit("✗ 没有 OC_APP_MCP_URL——先 `oc join` 接入 Contexture 应用,或 `oc run install` 重新装机。")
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
    if resp.get("error"):
        print(f"[oc run] {project or '(默认项目)'}: "
              f"work_next denied {resp.get('error')}: {resp.get('reason', '')}")
    automation = resp.get("automation_filtered")
    if isinstance(automation, dict) and automation.get("policy_unavailable"):
        print(f"[oc run] {project or '(默认项目)'}: "
              "automation policy authority 不可读，本轮零派发")


def _work_next_args(cfg, project, limit=None):
    capacity = limit if limit is not None else cfg.get("max_cards_per_poll")
    args = {
        "project": project,
        "automated": True,
        "limit": max(1, min(32, int(capacity or 1))),
        "runner_id": runner_identity(cfg),
    }
    executor = DRIVER_EXECUTOR.get(cfg.get("driver"))
    if executor:
        args["executor"] = executor
    hand_ref = str(cfg.get("hand_ref") or os.environ.get("OC_HAND_REF") or "").strip()
    if hand_ref:
        args["hand_ref"] = hand_ref
    if cfg.get("mode") == "notify" or not cfg.get("driver"):
        args["claim"] = False
    return args


def runner_identity(cfg):
    explicit = str(cfg.get("runner_id") or os.environ.get("OC_RUNNER_ID") or "").strip()
    if explicit:
        return explicit
    host = platform.node().strip() or "unknown-host"
    hand = str(os.environ.get("OC_HAND") or "runner").strip()
    return "%s:%s" % (host, hand)


def _lane_preflight(cfg, project, state):
    """Return a local denial reason before asking Brain to create a lease."""
    if cfg.get("mode") == "notify" or not cfg.get("driver"):
        return None
    if _budget_exceeded(cfg, state):
        return "runner.budget_exceeded:weekly_session_minutes=%s" % (
            (cfg.get("limits") or {}).get("weekly_session_minutes"))
    selected = DRIVER_REGISTRY.get(cfg.get("driver"))
    if selected is None:
        return "runner.driver_unsupported:%s" % (cfg.get("driver") or "(missing)")
    if not selected.descriptor.runnable:
        return "runner.driver_future:%s" % cfg.get("driver")
    health = selected.health(cfg)
    if not health.ready:
        return "runner.driver_unavailable:%s" % (health.reason or cfg.get("driver"))
    workdir = workdir_for(cfg, project)
    if not workdir:
        return "runner.no_workdir:%s" % project
    if not os.path.isdir(workdir):
        return "runner.workdir_missing:%s" % workdir
    try:
        WorkspaceManager(cfg).preflight(workdir)
    except DriverUnavailable as error:
        return "runner.workspace_unavailable:%s" % error
    return None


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


def _heartbeat(cfg, mcp, supervisor, state):
    """Publish lease-like node presence and detect a newer best-effort kick."""
    status = supervisor.status()
    selected = DRIVER_REGISTRY.get(cfg.get("driver"))
    health = "unknown"
    last_error = status.get("last_error") or ""
    if selected is not None:
        try:
            checked = selected.health(cfg)
            health = "ok" if checked.ready else "blocked"
            if not checked.ready and not last_error:
                last_error = str(checked.reason or "driver unavailable")
        except Exception as error:  # noqa: BLE001 -- presence must not stop polling
            health = "degraded"
            last_error = "%s:%s" % (type(error).__name__, error)
    if status.get("renew_errors") and health == "ok":
        health = "degraded"
    try:
        response = mcp.call("activity/activity-beat", {
            "node_id": runner_identity(cfg), "kind": "runner",
            "driver": str(cfg.get("driver") or ""),
            "executor": str(DRIVER_EXECUTOR.get(cfg.get("driver")) or ""),
            "hand_ref": str(cfg.get("hand_ref") or os.environ.get("OC_HAND_REF") or "") or None,
            "projects": list(cfg.get("projects") or {}),
            "capacity": status.get("capacity") or 0,
            "active": status.get("active") or 0,
            "health": health,
            "renew_errors": status.get("renew_errors") or 0,
            "last_error": last_error,
        })
    except Exception:  # presence failure must not terminate the local supervisor
        return False
    return False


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
    signal = mcp.call("work-execution/block-card", {
        "card_id": card.get("id"),
        "run_id": card.get("run_id"),
        "reason": reason,
        "board": card.get("board"),
        "runner_id": card.get("_runner_id"),
    })
    if isinstance(signal, dict):
        out = dict(signal)
        out.setdefault("sig", "blocked")
        out["reason"] = reason
        return out
    return {"sig": "blocked", "reason": reason}


def _finalize_runner_blocked(mcp, card, reason):
    """Close a prepared execution record as well as the Card when possible."""
    try:
        return _finalize_outcome(mcp, card, {"sig": "blocked", "reason": reason})
    except DriverUnavailable:
        # Lease/checkpoint authority may already be gone.  The terminal Card
        # mutation still has its own run-id fence and will surface stale writes.
        return _signal_runner_blocked(mcp, card, reason)


def _cancel_gateway_run(cfg, card):
    """Best-effort stop for an exact Hermes run before releasing its Card.

    A Gateway observation/checkpoint failure must not leave the remote Agent
    executing after Runner has marked the lease blocked.  The durable opaque
    handle is the only accepted target; missing/invalid handles are a no-op.
    """
    if cfg.get("driver") != "hermes-acp":
        return
    checkpoint = card.get("_checkpoint") if isinstance(card.get("_checkpoint"), dict) else {}
    handle = checkpoint.get("external_handle") if isinstance(checkpoint, dict) else {}
    run_id = str((handle or {}).get("gateway_run_id") or "")
    if not run_id:
        return
    try:
        GW.cancel_run(run_id, cfg=cfg)
    except GW.GatewayError:
        pass


def _checkpoint_writer(mcp, cfg, card, execution_id):
    def write(state, *, external_handle=None, cursor=None, pending_request_id=None):
        handle = dict(external_handle or {})
        current = card.get("_checkpoint") if isinstance(card.get("_checkpoint"), dict) else {}
        prior = current.get("external_handle") if isinstance(current, dict) else {}
        frozen = prior.get("tool_policy") if isinstance(prior, dict) else None
        if not isinstance(frozen, dict):
            frozen = card.get("_tool_policy")
        if isinstance(frozen, dict):
            # Driver callbacks may carry opaque handles but may never replace
            # the permission receipt fixed by Runner Core.
            handle["tool_policy"] = frozen
        result = EXECUTION.checkpoint(
            execution_id=execution_id, card_id=card.get("id"),
            claim_run_id=card.get("run_id"), board=card.get("board"), owner=card.get("_owner"),
            runner_id=runner_identity(cfg), driver=cfg.get("driver"),
            executor=DRIVER_EXECUTOR.get(cfg.get("driver")) or cfg.get("engine") or "",
            state=state, external_handle=handle,
            cursor=str(cursor) if cursor is not None else None,
            pending_request_id=pending_request_id)
        if not isinstance(result, dict) or not result.get("ok"):
            raise DriverUnavailable("execution checkpoint denied:%s" %
                                    ((result or {}).get("reason") or
                                     (result or {}).get("error") or "unknown"))
        execution = result.get("execution") or {}
        # Keep the in-memory Card aligned with Brain after every Driver cursor/
        # handle update.  Core finalization then preserves process session IDs,
        # workspaces and other opaque recovery evidence instead of rebuilding a
        # terminal checkpoint from the stale value loaded before execution.
        card["_checkpoint"] = execution
        return execution
    return write


def _prepare_execution(cfg, mcp, card):
    """Load a recoverable attempt or create a durable execution identity."""
    previous = EXECUTION.latest(card.get("board"), card.get("id"), card.get("_owner"))
    prior_handle = previous.get("external_handle") if isinstance(previous, dict) else None
    has_terminal_outcome = (isinstance(prior_handle, dict)
                            and isinstance(prior_handle.get("terminal_outcome"), dict))
    reusable = (isinstance(previous, dict)
                and (previous.get("state") in {"starting", "running", "waiting_human", "recovering"}
                     or (previous.get("state") == "terminal" and has_terminal_outcome))
                and previous.get("driver") == cfg.get("driver")
                and previous.get("runner_id") == runner_identity(cfg))
    execution_id = (previous.get("execution_id") if reusable
                    else "exec_" + secrets.token_hex(12))
    writer = _checkpoint_writer(mcp, cfg, card, execution_id)
    card["_checkpoint"] = previous if reusable else None
    card["_checkpoint_fn"] = writer
    card["execution_id"] = execution_id
    prior_handle = previous.get("external_handle") if isinstance(previous, dict) else {}
    frozen_policy = prior_handle.get("tool_policy") if isinstance(prior_handle, dict) else None
    receipt = TOOL_POLICY.materialize(
        card.get("tool_policy"), cfg, cfg.get("driver"), frozen=frozen_policy)
    card["_tool_policy"] = receipt
    initial_handle = dict(prior_handle) if reusable and isinstance(prior_handle, dict) else {}
    initial_handle["tool_policy"] = receipt
    writer("recovering" if reusable else "starting",
           external_handle=initial_handle,
           cursor=(previous or {}).get("cursor") if reusable else None,
           pending_request_id=(previous or {}).get("pending_request_id") if reusable else None)
    return card


def _finalize_outcome(mcp, card, outcome):
    """The only normal Driver-outcome → Brain mutation boundary."""
    out = dict(outcome or {})
    sig = out.get("sig")
    if sig == "cancelled":
        return out
    # 先把待提交终态持久化，再调 work_signal。如果只在 Gateway 里记 terminal，
    # 而随后 Brain 网络瞬断，下次轮询会重新启动外部 Agent，重复产生副作用。
    # HITL 仍保持 waiting_human，因为它的可恢复事实是 pending request，不是终态交付。
    hitl_request = out.get("hitl_request") if isinstance(out.get("hitl_request"), dict) else None
    if sig in {"done", "blocked", "failed"} and hitl_request is None:
        writer = card.get("_checkpoint_fn")
        if callable(writer):
            prior = ((card.get("_checkpoint") or {}).get("external_handle")
                     if isinstance(card.get("_checkpoint"), dict) else {})
            handle = dict(prior) if isinstance(prior, dict) else {}
            if card.get("_workspace"):
                handle["workspace"] = card.get("_workspace")
            if out.get("gateway_run_id"):
                handle["gateway_run_id"] = out.get("gateway_run_id")
            handle["terminal_outcome"] = {
                key: out.get(key) for key in
                ("sig", "result", "summary", "reason", "gateway_run_id", "runlog")
                if out.get(key) is not None
            }
            writer("terminal", external_handle=handle)
    elif sig == "blocked" and hitl_request is not None:
        # Persist the complete pending projection before crossing the Brain
        # boundary.  If that MCP call drops, the next claim must re-submit the
        # same request, not restart the external Agent and ask/charge again.
        writer = card.get("_checkpoint_fn")
        if callable(writer):
            prior = ((card.get("_checkpoint") or {}).get("external_handle")
                     if isinstance(card.get("_checkpoint"), dict) else {})
            handle = dict(prior) if isinstance(prior, dict) else {}
            handle["pending_outcome"] = {
                key: out.get(key) for key in
                ("sig", "reason", "gateway_run_id", "runlog")
                if out.get(key) is not None
            }
            handle["pending_outcome"]["hitl_request"] = dict(hitl_request)
            writer("waiting_human", external_handle=handle,
                   pending_request_id=str(hitl_request.get("request_id") or "") or None)
    if sig == "done":
        args = {"card_id": card.get("id"), "run_id": card.get("run_id"),
                "board": card.get("board"),
                "runner_id": card.get("_runner_id"),
                "result": out.get("result") or "Agent run completed",
                "summary": out.get("summary") or out.get("result") or "Agent run completed"}
        signal = mcp.call("work-execution/complete-card", args)
    elif sig == "blocked" and hitl_request is not None:
        signal = HITL.project(mcp, card, hitl_request)
    elif sig in {"blocked", "failed"}:
        signal = mcp.call("work-execution/block-card", {
            "card_id": card.get("id"), "run_id": card.get("run_id"),
            "board": card.get("board"),
            "runner_id": card.get("_runner_id"),
            "reason": out.get("reason") or "runner.%s" % sig})
    else:
        return out
    out["brain_signal"] = signal
    if isinstance(signal, dict) and signal.get("ok") is False:
        out["stale"] = signal.get("stale", True)
        out["reason"] = signal.get("reason") or signal.get("error") or out.get("reason")
    return out


def _run_card(cfg, mcp, card, project):
    card = dict(card)
    card.setdefault("project", project)
    card["_runner_id"] = runner_identity(cfg)
    driver = cfg.get("driver")
    selected = DRIVER_REGISTRY.get(driver)
    if selected is not None and not selected.descriptor.runnable:
        reason = "runner.driver_future:%s" % driver
        return _signal_runner_blocked(mcp, card, reason)
    if selected is None:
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
        context = mcp.call("work-execution/card-context", {
            "card_id": card.get("id"), "board": card.get("board"),
            "session": True, "receiver": "assistant"})
        if not isinstance(context, dict) or context.get("ok") is False:
            return _signal_runner_blocked(
                mcp, card, "runner.session_envelope_unavailable:%s" %
                ((context or {}).get("error") if isinstance(context, dict) else "invalid-response"))
        card = _prepare_execution(cfg, mcp, card)
        effective_policy = ((card.get("_tool_policy") or {}).get("effective")
                            if isinstance(card.get("_tool_policy"), dict) else {})
        if isinstance(effective_policy, dict) and effective_policy.get("enforcement") == "denied":
            return _finalize_outcome(mcp, card, {
                "sig": "blocked",
                "reason": "runner.tool_policy_denied:%s" %
                          (effective_policy.get("denied_reason") or "unsupported"),
            })
        prior_handle = ((card.get("_checkpoint") or {}).get("external_handle")
                        if isinstance(card.get("_checkpoint"), dict) else {})
        cached_outcome = (prior_handle or {}).get("terminal_outcome") if isinstance(prior_handle, dict) else None
        if isinstance(cached_outcome, dict):
            # 上一次外部 Agent 已终结，只重试 Brain 收卡，严禁重跑 Driver。
            return _finalize_outcome(mcp, card, cached_outcome)
        cached_pending = (prior_handle or {}).get("pending_outcome") if isinstance(prior_handle, dict) else None
        pending_answer = ((card.get("_checkpoint") or {}).get("pending_answer")
                          if isinstance(card.get("_checkpoint"), dict) else None)
        if isinstance(cached_pending, dict) and not isinstance(pending_answer, dict):
            # 上一次 Agent 已经问完，只是持久投影那一跳失败；只重交请求。
            return _finalize_outcome(mcp, card, cached_pending)
        if isinstance(cached_pending, dict) and isinstance(pending_answer, dict):
            # 人已经答了，清掉“待重交请求”再把答复交给 Driver 做热/冷恢复。
            clean_handle = dict(prior_handle)
            clean_handle.pop("pending_outcome", None)
            card["_checkpoint_fn"](
                "recovering", external_handle=clean_handle,
                cursor=(card.get("_checkpoint") or {}).get("cursor"),
                pending_request_id=(card.get("_checkpoint") or {}).get("pending_request_id"))
        manager = WorkspaceManager(cfg)
        workspace = manager.prepare(card, workdir)
        card["workdir"] = workspace.path
        card["_workspace"] = workspace.path
        prior_handle = ((card.get("_checkpoint") or {}).get("external_handle")
                        if isinstance(card.get("_checkpoint"), dict) else {})
        durable_handle = dict(prior_handle) if isinstance(prior_handle, dict) else {}
        durable_handle["workspace"] = workspace.path
        card["_checkpoint_fn"]("starting", external_handle=durable_handle)
        outcome = selected.run(card, context, cfg, mcp)
        outcome = _finalize_outcome(mcp, card, outcome)
        manager.release(workspace, outcome)
        return outcome
    except DriverUnavailable as error:
        _cancel_gateway_run(cfg, card)
        return _finalize_runner_blocked(
            mcp, card, "runner.driver_unavailable:%s" % error)
    except GW.GatewayError as error:
        _cancel_gateway_run(cfg, card)
        return _finalize_runner_blocked(
            mcp, card, "runner.gateway_%s:%s" % (error.code, error))
    except McpError as error:
        print(f"[oc run] MCP 失败:{error}")
        return {"sig": "failed", "reason": str(error)}
    except Exception as error:  # noqa: BLE001
        _cancel_gateway_run(cfg, card)
        return _finalize_runner_blocked(
            mcp, card, "runner.failed:%s" % type(error).__name__)


def loop(cfg, mcp, *, once=False):
    """Poll work and execute cards when a supported driver is configured."""
    if not cfg["projects"]:
        print("[oc run] 未在 ~/.oc/runner.yaml 配置任何 project —— 不会领取任何卡。")
    backoff = Backoff(cfg["poll"]["idle_seconds"], cfg["poll"]["max_backoff_seconds"])
    seen_notifications = set()
    state = _read_state()
    state["runner"] = {
        "driver": cfg.get("driver"),
        "engine": cfg.get("engine"),
        "executor": DRIVER_EXECUTOR.get(cfg.get("driver")),
        "supported": cfg.get("driver") in SUPPORTED_DRIVERS,
        "gateway_configured": (
            DRIVER_REGISTRY.get(cfg.get("driver")).configured(cfg)
            if DRIVER_REGISTRY.get(cfg.get("driver")) else None),
    }
    _usage(state)
    # Runner attempt records are Runner-owned, but their partition key is the
    # authenticated caller.  Resolve it once from the Contexture account
    # surface rather than trusting a config value supplied by the machine.
    try:
        identity = mcp.call("account/get-my-account")
        if isinstance(identity, dict) and identity.get("principal"):
            state["principal"] = identity["principal"]
    except Exception:
        pass
    try:
        active_executions = EXECUTION.list_active(
            state.get("principal"), runner_id=runner_identity(cfg), limit=100) if state.get("principal") else []
        reconciled = {"ok": bool(state.get("principal")), "count": len(active_executions),
                      "executions": active_executions}
        closed = 0
        for execution in active_executions:
            if execution.get("state") not in {"starting", "running", "recovering"}:
                continue
            try:
                alive = mcp.call("work-execution/check-run", {
                    "card_id": execution.get("card_id"),
                    "run_id": execution.get("claim_run_id"), "board": execution.get("board"),
                })
                if not isinstance(alive, dict) or alive.get("alive") is not False:
                    continue
                result = EXECUTION.abandon(
                    execution_id=execution.get("execution_id"), board=execution.get("board"),
                    card_id=execution.get("card_id"), owner=state.get("principal"),
                    runner_id=execution.get("runner_id"), driver=execution.get("driver"),
                    executor=execution.get("executor"), claim_run_id=execution.get("claim_run_id"), state="lost")
                if isinstance(result, dict) and result.get("ok"):
                    closed += 1
            except Exception:
                continue
        state["reconcile"] = {
            "at": RUNLOG.now_iso(), "count": int((reconciled or {}).get("count") or 0),
            "closed": closed, "ok": bool((reconciled or {}).get("ok")),
        }
    except Exception as error:
        state["reconcile"] = {"at": RUNLOG.now_iso(), "count": 0, "ok": False,
                              "error": "%s:%s" % (type(error).__name__, error)}
    supervisor = Supervisor(cfg, _run_card)

    def collect(items):
        for active, outcome in items:
            _record_run(state, active.card, outcome)
            print(f"[oc run] {active.card.get('id')} → {outcome.get('sig')}")

    try:
        # Presence must exist before the first claim attempt.  Otherwise a
        # fallback Node can be denied by the very routing snapshot it is about
        # to publish, producing one avoidable idle cycle after every restart.
        _heartbeat(cfg, mcp, supervisor, state)
        while True:
            collect(supervisor.poll(mcp))
            had_work = False
            for project in cfg["projects"]:
                capacity = (max(1, int(cfg.get("max_cards_per_poll") or 1))
                            if cfg.get("mode") == "notify" or not cfg.get("driver")
                            else supervisor.available(project))
                if capacity <= 0:
                    continue
                denial = _lane_preflight(cfg, project, state)
                if denial:
                    print(f"[oc run] 跳过领卡 {project}: {denial}")
                    continue
                pending_cap = int((cfg.get("limits") or {}).get("max_pending_human") or 0)
                if pending_cap > 0 and cfg.get("mode") == "execute":
                    try:
                        pending = mcp.call("work-execution/pending-work", {
                            "project": project, "limit": min(200, pending_cap + 1)})
                    except McpError as error:
                        print(f"[oc run] work_pending({project}) 失败:{error}")
                        continue
                    if int((pending or {}).get("count") or 0) >= pending_cap:
                        print(f"[oc run] 跳过领卡 {project}: pending human 已达 {pending_cap}")
                        continue
                try:
                    resp = mcp.call("work-execution/next-work", _work_next_args(cfg, project, capacity))
                except McpError as e:
                    print(f"[oc run] work_next({project}) 失败:{e}")
                    continue
                _log_response_notes(resp, project)
                if resp.get("principal"):
                    state["principal"] = resp["principal"]
                for card in resp.get("awaiting") or []:
                    card["_runner_id"] = runner_identity(cfg)
                    card["_owner"] = resp.get("principal") or state.get("principal")
                    key = (card.get("id"), card.get("run_id"))
                    had_work = True
                    if cfg.get("mode") == "notify" or not cfg.get("driver"):
                        if key in seen_notifications:
                            continue
                        seen_notifications.add(key)
                        notify(card)
                        continue
                    if supervisor.submit(cfg, mcp, card, project):
                        print(f"[oc run] 执行 {card.get('board')}/{card.get('id')} via {cfg.get('driver')}")
            if once:
                collect(supervisor.drain(mcp))
            state["last_poll_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
            state["runner"]["last_seen"] = state["last_poll_at"]
            state["runner"]["active"] = supervisor.active_count()
            kicked = _heartbeat(cfg, mcp, supervisor, state)
            _write_state(state)
            runlog_cfg = cfg.get("runlog") or DEFAULT_CONFIG["runlog"]
            RUNLOG.prune(runlog_cfg.get("dir") or DEFAULT_CONFIG["runlog"]["dir"],
                         runlog_cfg.get("keep_days", DEFAULT_CONFIG["runlog"]["keep_days"]))
            if once:
                return {"had_work": had_work, "state": state}
            delay = 0 if kicked else backoff.next(had_work)
            heartbeat = supervisor.next_tick_in()
            delay = min(delay, heartbeat) if heartbeat is not None else delay
            # Heartbeat slices make `/do` kick reduce idle latency while the
            # authoritative work_next poll remains the correctness path.
            wake = max(1.0, float((cfg.get("poll") or {}).get("wake_seconds") or 5))
            remaining = max(0.0, delay)
            while remaining > 0:
                interval = min(wake, remaining)
                time.sleep(interval)
                remaining -= interval
                if _heartbeat(cfg, mcp, supervisor, state):
                    break
    finally:
        supervisor.shutdown(wait=True)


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
    tpl_path = os.path.join(RUNNER_ROOT, "service", "oc-run.service")
    with open(tpl_path, encoding="utf-8") as f:
        return f.read()


def _install_systemd():
    unit_dir = os.path.expanduser("~/.config/systemd/user")
    os.makedirs(unit_dir, exist_ok=True)
    unit_path = os.path.join(unit_dir, "oc-run.service")
    with open(unit_path, "w", encoding="utf-8") as f:
        f.write(_systemd_unit_text())
    print(f"· 已写 {unit_path}")
    template_src = os.path.join(RUNNER_ROOT, "service", "oc-run@.service")
    template_path = os.path.join(unit_dir, "oc-run@.service")
    with open(template_src, encoding="utf-8") as src, open(template_path, "w", encoding="utf-8") as dst:
        dst.write(src.read())
    print(f"· 已写 {template_path}(多实例模板，未自动 enable)")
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
        print(f"  手动导入模板:{os.path.join(RUNNER_ROOT, 'service', 'oc-run-task.xml')}")
    else:
        print(f"✅ 计划任务 {task_name} 已装(登录时启动;默认 enabled:false,不会真的领卡)。")


def _persist_env():
    """把当前 shell 已解析好的 OC_APP_MCP_URL/OC_TOKEN/OC_HAND 快照进 `~/.oc/runner.env`——
    systemd/计划任务没有交互 shell 的 env,得有个持久点供以后每次开机读。0600:装的是准入 token。"""
    os.makedirs(OC_DIR, exist_ok=True)
    lines = []
    # Only explicit Runner inputs are copied.  The file is mode 0600 and is the
    # service manager's local secret source; never snapshot the whole shell.
    for key in ("OC_APP_MCP_URL", "OC_TOKEN", "OC_HAND", "OC_RUNNER_ID", "OC_HAND_REF",
                "OC_HERMES_GATEWAY_URL", "OC_RUNNER_GATEWAY_KEY",
                "OC_HERMES_GATEWAY_KEY"):
        val = os.environ.get(key)
        if val:
            lines.append(f"{key}={val}")
    if not lines:
        print("⚠ 当前 env 里没有 OC_APP_MCP_URL/OC_TOKEN——`oc run install` 最好在刚 `oc join` 过的同一个 shell 里跑。")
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
    print(f"  runner_id: {runner_identity(cfg)}")
    if cfg["projects"]:
        for _slug, _spec in sorted(cfg["projects"].items()):
            _dir = _spec.get("workdir") if isinstance(_spec, dict) else _spec
            _concurrency = (_spec.get("concurrency") if isinstance(_spec, dict) else None)
            _suffix = f" (concurrency={_concurrency})" if _concurrency is not None else ""
            print(f"  project: {_slug} → "
                  f"{_dir or '⚠ 未配 workdir(领卡前fail-closed)'}{_suffix}")
    else:
        print("  projects: (未配置 —— 不会领取任何卡)")
    print(f"  mode: {cfg['mode']}  max_cards_per_poll: {cfg['max_cards_per_poll']}")
    print(f"  engine: {cfg['engine']}  driver: {cfg['driver']}")
    selected = DRIVER_REGISTRY.get(cfg.get("driver"))
    if selected and selected.descriptor.runnable:
        health = selected.health(cfg)
        print(f"  driver_health: {'ready' if health.ready else 'missing'}"
              + (f" ({health.reason})" if health.reason else ""))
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
    print(f"  最近 {min(5, len(runs))} 个 run:" if runs else "  最近的 run:(还没有成功执行)")
    for r in runs[-5:]:
        print(f"    · {r}")
    return 0


def cmd_logs(args):
    cfg = load_config()
    runlog_dir = os.path.expanduser(cfg["runlog"]["dir"])
    if not os.path.isdir(runlog_dir) or not os.listdir(runlog_dir):
        print(f"(runlog 目录 {runlog_dir} 还是空的——成功启动 Driver run 后才会有内容)")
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
