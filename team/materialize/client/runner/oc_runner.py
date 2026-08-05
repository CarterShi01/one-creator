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

OC_DIR = os.path.expanduser("~/.oc")
CONFIG_PATH = os.path.join(OC_DIR, "runner.yaml")
ENV_PATH = os.path.join(OC_DIR, "runner.env")
RUNNER_DIR = os.path.join(OC_DIR, "runner")
STATE_PATH = os.path.join(RUNNER_DIR, "state.json")
SELF_PATH = os.path.abspath(__file__)

DEFAULT_CONFIG = {
    "enabled": False,
    "projects": [],
    "engine": "hermes",
    "driver": "hermes-acp",
    "poll": {"idle_seconds": 30, "max_backoff_seconds": 300},
    "concurrency": 1,
    "limits": {"weekly_session_minutes": 600},
    "runlog": {"dir": "~/.oc/runlogs", "keep_days": 30, "push": False},
}

NOT_ENABLED_MSG = "本机 runner 未启用,改 ~/.oc/runner.yaml"


# ── 配置 ─────────────────────────────────────────────────────────────────────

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


def notify(card):
    title = "OC · 有一张卡在等你"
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


def loop(cfg, mcp):
    """W0:只 `work_next` + 通知,不起任何会话。"""
    if not cfg["projects"]:
        print("[oc run] 未在 ~/.oc/runner.yaml 配置任何 project —— 不会领取任何卡。")
    backoff = Backoff(cfg["poll"]["idle_seconds"], cfg["poll"]["max_backoff_seconds"])
    seen = set()
    state = _read_state()
    while True:
        had_work = False
        for project in cfg["projects"]:
            try:
                resp = mcp.call("work_next", {"project": project})
            except McpError as e:
                print(f"[oc run] work_next({project}) 失败:{e}")
                continue
            _log_response_notes(resp, project)
            if resp.get("principal"):
                state["principal"] = resp["principal"]
            for card in resp.get("awaiting") or []:
                key = (card.get("id"), card.get("run_id"))
                if key in seen:
                    continue
                seen.add(key)
                had_work = True
                notify(card)
        state["last_poll_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        _write_state(state)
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
    print(f"  projects: {cfg['projects'] or '(未配置)'}")
    print(f"  engine: {cfg['engine']}  driver: {cfg['driver']}")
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


VERBS = {"start": cmd_start, "install": cmd_install, "status": cmd_status, "logs": cmd_logs}


def main(argv):
    if not argv or argv[0] not in VERBS:
        print("用法:oc run <start|install|status|logs> [...]", file=sys.stderr)
        return 2
    return VERBS[argv[0]](argv[1:]) or 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
