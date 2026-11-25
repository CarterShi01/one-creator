"""``oc-hosting``: connect this computer to an OC and run hosted Tasks here."""

from __future__ import annotations

import argparse
import json
import logging
import logging.handlers
import signal
import sys
import threading
from pathlib import Path

from . import __version__, catalog, pairing, service
from .config import CONFIRM_LEVELS, LIMITS, WORKTREE_MODES, Config, Credentials, Paths
from .driver import Driver
from .engine.acp import AcpEngine
from .field_report import load_report, report_fingerprint, route_report, submit_report
from .http import HttpError, check_base_url, json_request
from .oc import LeaseClient, McpSession, OCError
from .wake import WakeListener, WakeSignals
from .state import State

WAITING_APPROVAL = 75


def _out(text: str = "") -> None:
    print(text, flush=True)


def _require_connected(config: Config) -> None:
    if not config.connected:
        raise SystemExit("还没有连接 OC。先运行：oc-hosting connect https://你的-oc-地址")


# --------------------------------------------------------------- connect
def _engine(config: Config, paths: Paths) -> AcpEngine:
    return AcpEngine(state_dir=paths.state_dir)


def _names() -> dict[str, str]:
    return {row["id"]: row["name"] for row in catalog.hosting_agents()}


def _agent_report(config: Config, paths: Paths) -> dict[str, str]:
    return _engine(config, paths).agents()


def cmd_connect(args, paths: Paths) -> int:
    config = Config.load(paths)
    if args.label:
        config.machine_label, config.machine_ref = args.label, ""
        config.__post_init__()
    if args.token:
        if not args.oc_url:
            raise SystemExit("用法：oc-hosting connect <OC 地址> --token <安装码>")
        pairing.register(check_base_url(args.oc_url), args.token, config, paths)
    else:
        pending = pairing.PendingLink.load(paths)
        if args.code:
            if pending is None:
                raise SystemExit("没有待完成的连接（可能已过期）。请重新运行 oc-hosting connect <OC 地址>")
            link = pending
        else:
            config.oc_url = check_base_url(args.oc_url)
            link = pairing.start(config, paths)
            _out("在任意设备上打开下面的地址，确认允许这台机器连接：")
            _out(f"  {link.verification_url}")
            _out(f"  接入码：{link.user_code}（10 分钟内有效）")
            _out("确认后页面会给出一个授权码。")
            if not sys.stdin.isatty():
                _out("拿到授权码后运行：oc-hosting connect --code <授权码>")
                return WAITING_APPROVAL
            try:
                code = input("请粘贴授权码：").strip()
            except EOFError:
                code = ""
            if not code:
                _out("没有输入授权码。拿到后运行：oc-hosting connect --code <授权码>")
                return WAITING_APPROVAL
            args.code = code
        pairing.finish(link, args.code, config, paths)
    config = Config.load(paths)
    _out(f"已连接 {config.oc_url}（本机：{config.machine_label}）")
    try:
        report = _agent_report(config, paths)
        names = _names()
        ready = [names.get(agent, agent) for agent, state in report.items() if state == "ready"]
        _out("本机可驱动的 Agent：" + ("、".join(ready) if ready else "暂无（安装并登录 Claude Code、Codex 等任一 Agent 后自动出现）"))
    except Exception as error:  # noqa: BLE001 - the connection itself succeeded
        _out(f"本机引擎暂未就绪：{error}（后台服务启动时会再试）")
    if not args.no_service:
        try:
            _out(service.install(paths))
        except RuntimeError as error:
            _out(f"没有安装后台服务：{error}")
    if not config.projects:
        _out("")
        _out("最后一步：告诉托管每个项目在本机的哪个文件夹（只会为这些项目领任务）：")
        _out("  oc-hosting project add <项目名> <文件夹>")
    return 0


def _agents_from(value: str | None) -> list[str]:
    if not value:
        return []
    chosen = [item.strip() for item in value.split(",") if item.strip()]
    known = catalog.agent_ids()
    unknown = [item for item in chosen if item not in known]
    if unknown:
        raise SystemExit("不支持的 Agent：" + "、".join(unknown) + "；支持：" + "、".join(known))
    return chosen


# --------------------------------------------------------------- settings
def cmd_project(args, paths: Paths) -> int:
    config = Config.load(paths)
    if args.action == "add":
        folder = config.add_project(args.project, args.folder)
        config.save(paths)
        _out(f"项目 {args.project} → {folder}")
        _out("托管会在下一次向 OC 登记时（几秒到十分钟内，或重启服务后）开始为它领任务。")
    elif args.action == "remove":
        if config.projects.pop(args.project, None) is None:
            raise SystemExit(f"没有配置项目 {args.project}")
        config.save(paths)
        _out(f"已移除项目 {args.project}")
    else:
        if not config.projects:
            _out("还没有配置项目。用 oc-hosting project add <项目名> <文件夹> 添加。")
        for project, folder in sorted(config.projects.items()):
            _out(f"{project}\t{folder}")
    return 0


def cmd_agents(args, paths: Paths) -> int:
    config = Config.load(paths)
    enable, disable = _agents_from(args.enable), _agents_from(args.disable)
    if args.only is not None:
        config.agents = _agents_from(args.only)
    for agent in enable:
        if config.agents and agent not in config.agents:
            config.agents.append(agent)
    for agent in disable:
        if not config.agents:
            config.agents = [kind for kind in catalog.agent_ids() if kind not in disable]
        elif agent in config.agents:
            config.agents.remove(agent)
    if enable or disable or args.only is not None:
        config.save(paths)
    try:
        report = _agent_report(config, paths)
    except Exception as error:  # noqa: BLE001 - still show the allowlist
        report = {}
        _out(f"（本机引擎未就绪，无法读取 Agent 状态：{error}）")
    labels = {"ready": "就绪", "installed": "已安装", "not-installed": "未安装", "needs-auth": "需要登录",
              "version-too-low": "版本过低", "launch-failed": "启动失败"}
    for row in catalog.hosting_agents():
        agent = row["id"]
        allowed = not config.agents or agent in config.agents
        state = labels.get(report.get(agent, ""), report.get(agent, "—"))
        _out(f"{row['name']}\t{agent}\t{state}\t{'允许' if allowed else '已停用'}")
    _out("默认驱动所有就绪的 Agent；用 --only claude,codex 限定，--disable 停用。")
    return 0


def cmd_set(args, paths: Paths) -> int:
    config = Config.load(paths)
    if args.key == "worktrees":
        if args.value not in WORKTREE_MODES:
            raise SystemExit("worktrees 只能是 " + "、".join(WORKTREE_MODES))
        config.worktrees = args.value
    elif args.key == "confirm":
        if args.value not in CONFIRM_LEVELS:
            raise SystemExit("confirm 只能是 " + "、".join(CONFIRM_LEVELS))
        config.confirm = args.value
        if config.confirm == "never":
            _out("注意：never 让 Agent 不经确认执行任何操作。只建议在专用虚拟机里使用。")
    elif args.key in LIMITS:
        try:
            setattr(config, args.key, int(args.value))
        except ValueError:
            raise SystemExit(f"{args.key} 需要一个整数") from None
    else:
        raise SystemExit("可设置：" + "、".join([*LIMITS, "worktrees", "confirm"]))
    config.save(paths)
    _out(f"{args.key} = {getattr(config, args.key)}（重启服务后生效：oc-hosting service install）")
    return 0


# ------------------------------------------------------------ status/run
def cmd_status(args, paths: Paths) -> int:
    config = Config.load(paths)
    state = State.load(paths)
    report: dict = {
        "version": __version__, "connected": config.connected, "oc_url": config.oc_url or None,
        "machine": config.machine_ref, "machine_label": config.machine_label,
        "agents": config.agents, "projects": config.projects,
        "concurrency": config.concurrency, "holds": [
            {"task": hold.task_ref, "title": hold.title, "agent": hold.agent, "slot": hold.slot,
             "round": hold.round, "restarts": hold.restarts} for hold in state.holds],
        "service": service.status(),
        "budgets": {
            "day": state.budget_day or None,
            "tasks_started": state.tasks_started,
            "max_tasks_per_day": config.max_tasks_per_day,
            "max_task_minutes": config.max_task_minutes,
            "min_free_disk_gb": config.min_free_disk_gb,
        },
    }
    if config.connected:
        try:
            json_request("GET", config.oc_url + "/healthz", timeout=5)
            report["oc_reachable"] = True
        except HttpError as error:
            report["oc_reachable"] = error.status is not None
    if args.json:
        _out(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    _out(f"OC 托管 {__version__}")
    _out(f"OC：{config.oc_url or '未连接'}" + ("" if not config.connected else
         ("（可达）" if report.get("oc_reachable") else "（连不上）")))
    _out(f"本机：{config.machine_label}（{config.machine_ref}）  并发：{config.concurrency}")
    _out(f"预算：今天 {state.tasks_started}/{config.max_tasks_per_day} 个任务；"
         f"单任务 {config.max_task_minutes} 分钟；至少 {config.min_free_disk_gb} GB 空闲")
    _out(f"Agent：{'、'.join(config.agents) or '无'}  服务：{report['service']}")
    _out("项目：" + ("、".join(f"{k} → {v}" for k, v in sorted(config.projects.items())) or "无"))
    for hold in report["holds"]:
        _out(f"  正在做 {hold['task']} {hold['title']}（{hold['agent']}，第 {hold['round']} 轮）")
    return 0


def _logging(paths: Paths, verbose: bool) -> None:
    paths.state_dir.mkdir(parents=True, exist_ok=True)
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stderr)]
    handlers.append(logging.handlers.RotatingFileHandler(
        paths.log_file, maxBytes=2_000_000, backupCount=3, encoding="utf-8"))
    logging.basicConfig(level=logging.DEBUG if verbose else logging.INFO, handlers=handlers,
                        format="%(asctime)s %(levelname)s %(message)s")


def build_driver(config: Config, paths: Paths, *, engine=None,
                 on_state=None) -> tuple[Driver, WakeListener]:
    """The driver and the wake listener that feeds it (started by ``cmd_run``)."""

    token = Credentials(paths).machine
    if not token:
        raise SystemExit("没有本机凭据；请在 OC 里「添加电脑」后重新运行安装命令，或运行 oc-hosting connect")
    session = McpSession(config.oc_url, token)
    clients = {agent: LeaseClient(session, agent, machine=config.machine_ref)
               for agent in catalog.agent_ids()}
    state = State.load(paths)
    signals = WakeSignals()
    driver = Driver(config, engine or _engine(config, paths), clients, state=state,
                    save=lambda value: value.save(paths), mcp_token=token,
                    worktree_root=paths.state_dir / "worktrees", on_state=on_state,
                    wake=signals)
    return driver, WakeListener(config.oc_url, token, config.machine_ref, signals)


def state_line(state: str, reason: str | None, stream=None) -> None:
    """One JSON line on standard output; the application shows only what these say."""

    sink = stream or sys.stdout
    sink.write(json.dumps({"event": "state", "state": state, "reason": reason}) + "\n")
    sink.flush()


def _stop_when_input_closes(stop: threading.Event, stream=None) -> threading.Thread:
    """Stop when the process that started this one goes away or says so.

    The OC application owns hosting as a child process. A closed input is the
    one signal that works the same on every system and also arrives when the
    application dies, so leases are handed back instead of left to expire.
    """

    source = stream or sys.stdin

    def watch() -> None:
        try:
            while source.read(1):
                pass
        except (OSError, ValueError):
            pass
        stop.set()

    thread = threading.Thread(target=watch, name="oc-hosting-owner", daemon=True)
    thread.start()
    return thread


def cmd_run(args, paths: Paths) -> int:
    config = Config.load(paths)
    _require_connected(config)
    _logging(paths, args.verbose)
    state_line("starting", None)
    driver, listener = build_driver(config, paths, on_state=state_line)
    stop = threading.Event()
    for sign in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sign, lambda *_: stop.set())
    if getattr(args, "owned", False):
        _stop_when_input_closes(stop)
    problems = driver.register()
    if problems and len(problems) == len(driver.active):
        logging.getLogger("oc_hosting").error("无法向 OC 登记：%s", "；".join(problems))
    # Registered first: OC admits a wake connection only from a registered computer.
    listener.start(stop)
    driver.run(stop)
    return 0


def cmd_mcp_bridge(args, paths: Paths) -> int:
    from . import mcp_bridge

    return mcp_bridge.main()


def cmd_hosting(args, paths: Paths) -> int:
    from . import hosting

    return hosting.main(paths)


def cmd_service(args, paths: Paths) -> int:
    if args.action == "install":
        _require_connected(Config.load(paths))
        _out(service.install(paths))
    elif args.action == "uninstall":
        _out(service.uninstall())
    else:
        _out(service.status())
    return 0


def cmd_doctor(args, paths: Paths) -> int:
    config = Config.load(paths)
    ok = True

    def line(good: bool, text: str) -> None:
        nonlocal ok
        ok = ok and good
        _out(("✓ " if good else "✗ ") + text)

    line(config.connected, f"已连接 OC：{config.oc_url or '否'}")
    token = Credentials(paths).machine
    line(bool(token), "本机的 OC 凭据")
    line(bool(config.projects), f"已配置项目：{len(config.projects)} 个")
    if config.connected and token:
        try:
            McpSession(config.oc_url, token).invoke("work/dispatch-status", {})
            line(True, "OC 的 MCP 可调用")
        except OCError as error:
            line(False, f"调用 OC 失败：{error}")
    try:
        report = _agent_report(config, paths)
        names = _names()
        ready = [names.get(agent, agent) for agent, state in report.items() if state == "ready"
                 and (not config.agents or agent in config.agents)]
        line(bool(ready), "可驱动的 Agent：" + ("、".join(ready) or "无（安装并登录任一支持的 Agent）"))
    except Exception as error:  # noqa: BLE001 - doctor reports everything
        line(False, f"本机 Agent 检查失败：{error}")
    line(service.status() in {"active", "运行中"}, f"后台服务：{service.status()}")
    return 0 if ok else 1


def cmd_disconnect(args, paths: Paths) -> int:
    Credentials(paths).clear()
    config = Config.load(paths)
    config.oc_url, config.agents = "", []
    config.save(paths)
    try:
        service.uninstall()
    except Exception:  # noqa: BLE001
        pass
    _out("已断开并删除本机凭据。OC 里这台机器签发的凭据，请在 OC 的「接入」页面撤销。")
    return 0


def cmd_field_report(args, paths: Paths) -> int:
    report = load_report(args.file)
    if args.action == "validate":
        _out(json.dumps({
            "ok": True, "schema": report["schema"],
            "observation_id": report["observation_id"],
            "project": report["project"], "fingerprint": report_fingerprint(report),
        }, ensure_ascii=False))
        return 0
    config = Config.load(paths)
    _require_connected(config)
    token = Credentials(paths).machine
    if not token:
        raise RuntimeError("本机没有 OC 凭据，不能提交 Field Lab 报告")
    session = McpSession(config.oc_url, token)
    if args.action == "route":
        if not args.task_id or not args.confirm_fingerprint:
            raise ValueError("route 需要 --task-id 和 --confirm-fingerprint")
        folder = config.projects.get(report["project"])
        if not folder:
            raise ValueError("本机没有配置报告所属 Project 的修复目录")
        if not (Path(folder) / ".git").exists():
            raise ValueError("修复目录不是 Git worktree，不能建立隔离 lab 分支")
        if config.worktrees != "always":
            raise ValueError("受控修复要求先设置：oc-hosting set worktrees always")
        if config.agents and args.agent not in config.agents:
            raise ValueError(f"本机没有允许 {args.agent} Agent")
        result = route_report(session, report, task_id=args.task_id,
                              machine=config.machine_ref, agent=args.agent,
                              confirmed_fingerprint=args.confirm_fingerprint)
    else:
        result = submit_report(session, report, task_id=args.task_id)
    _out(json.dumps(result, ensure_ascii=False))
    return 0


# ----------------------------------------------------------------- parser
def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="oc-hosting", description="托管：在这台电脑上启动 Agent 执行 OC 任务")
    root.add_argument("--version", action="version", version=f"oc-hosting {__version__}")
    commands = root.add_subparsers(dest="command", required=True)

    connect = commands.add_parser("connect", help="连接中心 OC")
    connect.add_argument("oc_url", nargs="?", help="OC 地址，例如 https://oc.example.com")
    connect.add_argument("--token", help="OC「添加机器」页面给出的一次性安装码")
    connect.add_argument("--code", help="（备用）接入码流程里 OC 页面给出的授权码")
    connect.add_argument("--label", help="这台机器在 OC 里显示的名字（默认主机名）")
    connect.add_argument("--no-service", action="store_true", help="不安装后台服务")
    connect.set_defaults(handler=cmd_connect)

    project = commands.add_parser("project", help="项目 → 本机文件夹（只为这些项目领任务）")
    project.add_argument("action", choices=("add", "remove", "list"))
    project.add_argument("project", nargs="?")
    project.add_argument("folder", nargs="?")
    project.set_defaults(handler=cmd_project)

    agents = commands.add_parser("agents", help="查看或调整要驱动的 Agent")
    agents.add_argument("--enable", help="允许这些 Agent，逗号分隔")
    agents.add_argument("--disable", help="停用这些 Agent，逗号分隔")
    agents.add_argument("--only", help="只驱动这些 Agent，逗号分隔；空字符串恢复为全部就绪的")
    agents.set_defaults(handler=cmd_agents)

    settings = commands.add_parser("set", help="调整设置：" + "、".join([*LIMITS, "worktrees", "confirm"]))
    settings.add_argument("key")
    settings.add_argument("value")
    settings.set_defaults(handler=cmd_set)

    status = commands.add_parser("status", help="查看状态")
    status.add_argument("--json", action="store_true")
    status.set_defaults(handler=cmd_status)

    run = commands.add_parser("run", help="在前台运行（服务就是用它启动的）")
    run.add_argument("--verbose", action="store_true")
    run.add_argument("--owned", action="store_true",
                     help="由 OC 应用启动：标准输入关闭时交回任务并退出")
    run.set_defaults(handler=cmd_run)

    hosting = commands.add_parser("hosting", help="供 OC 应用调用：从标准输入读一条 JSON 请求，输出一条 JSON")
    hosting.set_defaults(handler=cmd_hosting)

    bridge = commands.add_parser("mcp-bridge", help="供 Agent 调用：把 stdio MCP 转到 OC 的 /mcp")
    bridge.set_defaults(handler=cmd_mcp_bridge)

    svc = commands.add_parser("service", help="后台服务")
    svc.add_argument("action", choices=("install", "uninstall", "status"))
    svc.set_defaults(handler=cmd_service)

    doctor = commands.add_parser("doctor", help="逐项检查")
    doctor.set_defaults(handler=cmd_doctor)

    disconnect = commands.add_parser("disconnect", help="断开并删除本机凭据")
    disconnect.set_defaults(handler=cmd_disconnect)

    field_report = commands.add_parser("field-report", help="校验、提交或受控路由 Windows Field Lab 报告")
    field_report.add_argument("action", choices=("validate", "submit", "route"))
    field_report.add_argument("file", help="oc.windows-field-observation/1 JSON 文件")
    field_report.add_argument("--task-id", help="不新建 Task，而是幂等附加到这个 Project Task")
    field_report.add_argument("--agent", default="codex",
                              help="route 时固定使用的本机 Agent（默认 codex）")
    field_report.add_argument("--confirm-fingerprint",
                              help="route 时人工复核并原样填写 validate 返回的指纹")
    field_report.set_defaults(handler=cmd_field_report)
    return root


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    paths = Paths.default()
    if args.command == "connect" and not args.code and not args.oc_url:
        raise SystemExit("用法：oc-hosting connect https://你的-oc-地址 [--token 安装码]")
    if args.command == "project" and args.action == "add" and not (args.project and args.folder):
        raise SystemExit("用法：oc-hosting project add <项目名> <文件夹>")
    if args.command == "project" and args.action == "remove" and not args.project:
        raise SystemExit("用法：oc-hosting project remove <项目名>")
    try:
        return int(args.handler(args, paths) or 0)
    except (ValueError, RuntimeError, OCError) as error:
        print(f"oc-hosting：{error}", file=sys.stderr)
        return 1


__all__ = ["build_driver", "main", "parser"]
