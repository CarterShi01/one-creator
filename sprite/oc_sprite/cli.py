"""``oc-sprite``: connect this machine to an OC and run unattended Tasks here."""

from __future__ import annotations

import argparse
import json
import logging
import logging.handlers
import signal
import sys
import threading

from . import __version__, detect, pairing, service
from .config import AGENT_KINDS, LIMITS, WORKTREE_MODES, Config, Credentials, Paths, Schedule
from .driver import Driver
from .engine.omnigent import OmnigentEngine
from .http import HttpError, check_base_url, json_request
from .oc import LeaseClient, McpSession, OCError
from .schedules import ScheduleRunner
from .state import State

WAITING_APPROVAL = 75


def _out(text: str = "") -> None:
    print(text, flush=True)


def _require_connected(config: Config) -> None:
    if not config.connected:
        raise SystemExit("还没有连接 OC。先运行：oc-sprite connect https://你的-oc-地址")


# --------------------------------------------------------------- connect
def cmd_connect(args, paths: Paths) -> int:
    config = Config.load(paths)
    pending = pairing.PendingLink.load(paths)
    if args.code:
        if pending is None:
            raise SystemExit("没有待完成的连接（可能已过期）。请重新运行 oc-sprite connect <OC 地址>")
        link = pending
    else:
        config.oc_url = check_base_url(args.oc_url)
        if args.label:
            config.machine_label = args.label
            config.machine_ref = ""
            config.__post_init__()
        link = pairing.start(config, paths)
        _out("在任意设备上打开下面的地址，确认允许这台机器连接：")
        _out(f"  {link.verification_url}")
        _out(f"  接入码：{link.user_code}（10 分钟内有效）")
        _out("确认后页面会给出一个授权码。")
        if not sys.stdin.isatty():
            _out(f"拿到授权码后运行：oc-sprite connect --code <授权码>")
            return WAITING_APPROVAL
        try:
            code = input("请粘贴授权码：").strip()
        except EOFError:
            code = ""
        if not code:
            _out("没有输入授权码。拿到后运行：oc-sprite connect --code <授权码>")
            return WAITING_APPROVAL
        args.code = code
    agents = _agents_from(args.agents) or detect.installed_agents() or list(AGENT_KINDS)
    result = pairing.finish(link, args.code, config, paths, agents)
    config = Config.load(paths)
    _out(f"已连接 {config.oc_url}（本机：{config.machine_label}，可驱动：{'、'.join(result['agents'])}）")
    missing = [row["agent"] for row in detect.agents() if row["agent"] in agents and not row["installed"]]
    if missing:
        _out(f"提示：本机还没装 {'、'.join(missing)}，装好并登录后小精灵才能驱动它。")
    _out("")
    _out("下一步：告诉小精灵每个项目在本机的哪个文件夹（只会为这些项目领任务）：")
    _out("  oc-sprite project add <项目名> <文件夹>")
    if not args.no_service:
        try:
            _out(service.install(paths))
        except RuntimeError as error:
            _out(f"没有安装后台服务：{error}")
    return 0


def _agents_from(value: str | None) -> list[str]:
    if not value:
        return []
    chosen = [item.strip() for item in value.split(",") if item.strip()]
    unknown = [item for item in chosen if item not in AGENT_KINDS]
    if unknown:
        raise SystemExit("不支持的 Agent：" + "、".join(unknown))
    return chosen


# --------------------------------------------------------------- settings
def cmd_project(args, paths: Paths) -> int:
    config = Config.load(paths)
    if args.action == "add":
        folder = config.add_project(args.project, args.folder)
        config.save(paths)
        _out(f"项目 {args.project} → {folder}")
        _out("小精灵会在下一次向 OC 登记时（几秒到十分钟内，或重启服务后）开始为它领任务。")
    elif args.action == "remove":
        if config.projects.pop(args.project, None) is None:
            raise SystemExit(f"没有配置项目 {args.project}")
        config.save(paths)
        _out(f"已移除项目 {args.project}")
    else:
        if not config.projects:
            _out("还没有配置项目。用 oc-sprite project add <项目名> <文件夹> 添加。")
        for project, folder in sorted(config.projects.items()):
            _out(f"{project}\t{folder}")
    return 0


def cmd_agents(args, paths: Paths) -> int:
    config = Config.load(paths)
    changed = False
    for agent in _agents_from(args.enable):
        if agent not in config.agents:
            _require_connected(config)
            credentials = Credentials(paths)
            pairing.issue_hand(config.oc_url, credentials.get("client"), config.machine_ref,
                               agent, credentials)
            config.agents.append(agent)
            changed = True
    for agent in _agents_from(args.disable):
        if agent in config.agents:
            config.agents.remove(agent)
            changed = True
    if changed:
        config.save(paths)
    for row in detect.agents():
        mark = "启用" if row["agent"] in config.agents else "未启用"
        installed = "已安装" if row["installed"] else "未安装"
        _out(f"{row['agent']}\t{mark}\t{installed}\t{row['path'] or ''}")
    return 0


def cmd_set(args, paths: Paths) -> int:
    config = Config.load(paths)
    if args.key == "worktrees":
        if args.value not in WORKTREE_MODES:
            raise SystemExit("worktrees 只能是 " + "、".join(WORKTREE_MODES))
        config.worktrees = args.value
    elif args.key == "omnigent_url":
        config.omnigent_url = args.value
    elif args.key == "full_access":
        if args.value not in {"true", "false"}:
            raise SystemExit("full_access 只能是 true 或 false")
        config.full_access = args.value == "true"
        if config.full_access:
            _out("注意：full_access 让 Agent 可以执行任何命令。只建议在专用虚拟机或容器里使用。")
    elif args.key in LIMITS:
        try:
            setattr(config, args.key, int(args.value))
        except ValueError:
            raise SystemExit(f"{args.key} 需要一个整数") from None
    else:
        raise SystemExit("可设置：" + "、".join([*LIMITS, "worktrees", "omnigent_url", "full_access"]))
    config.save(paths)
    _out(f"{args.key} = {getattr(config, args.key)}（重启服务后生效：oc-sprite service install）")
    return 0


def cmd_schedule(args, paths: Paths) -> int:
    config = Config.load(paths)
    if args.action == "add":
        schedule = Schedule(id=args.id, project=args.project, title=args.title,
                            description=args.description or "",
                            acceptance=list(args.acceptance or ()),
                            every_minutes=int(args.every or 0), daily_at=args.daily or "")
        config.schedules = [row for row in config.schedules if row.id != schedule.id] + [schedule]
        config.save(paths)
        _out(f"定时 {schedule.id}：{schedule.every} 在项目 {schedule.project} 建任务「{schedule.title}」")
    elif args.action == "remove":
        before = len(config.schedules)
        config.schedules = [row for row in config.schedules if row.id != args.id]
        if len(config.schedules) == before:
            raise SystemExit(f"没有定时 {args.id}")
        config.save(paths)
        _out(f"已移除定时 {args.id}")
    else:
        state = State.load(paths)
        for row in ScheduleRunner(config, state, None).summary():
            _out(f"{row['id']}\t{row['project']}\t{row['every']}\t下次 {row['next_run_at']}\t{row['title']}")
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
        "service": service.status(), "omnigent": detect.omnigent(),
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
    _out(f"OC 小精灵 {__version__}")
    _out(f"OC：{config.oc_url or '未连接'}" + ("" if not config.connected else
         ("（可达）" if report.get("oc_reachable") else "（连不上）")))
    _out(f"本机：{config.machine_label}（{config.machine_ref}）  并发：{config.concurrency}")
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


def build_driver(config: Config, paths: Paths, *, engine=None) -> Driver:
    credentials = Credentials(paths)
    tokens = {agent: credentials.hand(agent) for agent in config.agents if credentials.hand(agent)}
    if not tokens:
        raise SystemExit("没有任何 Agent 的凭据；请重新运行 oc-sprite connect")
    clients = {agent: LeaseClient(McpSession(config.oc_url, token), agent,
                                  machine=config.machine_ref)
               for agent, token in tokens.items()}
    state = State.load(paths)
    first = next(iter(clients.values()))
    engine = engine or OmnigentEngine(url=config.omnigent_url, full_access=config.full_access,
                                      data_dir=paths.state_dir / "omnigent")
    return Driver(config, engine, clients, state=state,
                  save=lambda value: value.save(paths),
                  schedules=ScheduleRunner(config, state, first), mcp_tokens=tokens)


def cmd_run(args, paths: Paths) -> int:
    config = Config.load(paths)
    _require_connected(config)
    _logging(paths, args.verbose)
    driver = build_driver(config, paths)
    stop = threading.Event()
    for sign in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sign, lambda *_: stop.set())
    problems = driver.register()
    if problems and len(problems) == len(driver.clients):
        logging.getLogger("oc_sprite").error("无法向 OC 登记：%s", "；".join(problems))
    driver.run(stop)
    return 0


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
    credentials = Credentials(paths)
    for agent in config.agents:
        line(bool(credentials.hand(agent)), f"{agent} 的 OC 凭据")
    for row in detect.agents():
        if row["agent"] in config.agents:
            line(row["installed"], f"{row['agent']} 已安装" + ("" if row["signed_in_hint"] else "（没找到登录痕迹，请确认已登录）"))
    line(bool(detect.omnigent()), "omnigent 已安装")
    line(bool(config.projects), f"已配置项目：{len(config.projects)} 个")
    if config.connected and config.agents and credentials.hand(config.agents[0]):
        try:
            client = LeaseClient(McpSession(config.oc_url, credentials.hand(config.agents[0])),
                                 config.agents[0], machine=config.machine_ref)
            client.session.invoke("work/dispatch-status", {})
            line(True, "OC 的 MCP 可调用")
        except OCError as error:
            line(False, f"调用 OC 失败：{error}")
    try:
        OmnigentEngine(url=config.omnigent_url, start=False,
                       data_dir=paths.state_dir / "omnigent").ensure_ready()
        line(True, "本机 Omnigent 在运行")
    except Exception as error:  # noqa: BLE001 - doctor reports everything
        line(False, f"本机 Omnigent：{error}（服务启动时会自动执行 omnigent start）")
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


# ----------------------------------------------------------------- parser
def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="oc-sprite", description="OC 小精灵：在这台机器上无人值守地执行 OC 任务")
    root.add_argument("--version", action="version", version=f"oc-sprite {__version__}")
    commands = root.add_subparsers(dest="command", required=True)

    connect = commands.add_parser("connect", help="连接中心 OC")
    connect.add_argument("oc_url", nargs="?", help="OC 地址，例如 https://oc.example.com")
    connect.add_argument("--code", help="在 OC 页面拿到的授权码（完成之前发起的连接）")
    connect.add_argument("--agents", help="要驱动的 Agent，逗号分隔：claude,codex（默认取本机已安装的）")
    connect.add_argument("--label", help="这台机器在 OC 里显示的名字（默认主机名）")
    connect.add_argument("--no-service", action="store_true", help="不安装后台服务")
    connect.set_defaults(handler=cmd_connect)

    project = commands.add_parser("project", help="项目 → 本机文件夹（只为这些项目领任务）")
    project.add_argument("action", choices=("add", "remove", "list"))
    project.add_argument("project", nargs="?")
    project.add_argument("folder", nargs="?")
    project.set_defaults(handler=cmd_project)

    agents = commands.add_parser("agents", help="查看或调整要驱动的 Agent")
    agents.add_argument("--enable")
    agents.add_argument("--disable")
    agents.set_defaults(handler=cmd_agents)

    settings = commands.add_parser("set", help="调整设置：" + "、".join([*LIMITS, "worktrees", "omnigent_url", "full_access"]))
    settings.add_argument("key")
    settings.add_argument("value")
    settings.set_defaults(handler=cmd_set)

    schedule = commands.add_parser("schedule", help="本机定时：到点在 OC 建一张无人值守任务")
    schedule.add_argument("action", choices=("add", "remove", "list"))
    schedule.add_argument("--id")
    schedule.add_argument("--project")
    schedule.add_argument("--title")
    schedule.add_argument("--description")
    schedule.add_argument("--acceptance", action="append", help="验收标准，可写多次")
    schedule.add_argument("--every", type=int, help="每隔 N 分钟")
    schedule.add_argument("--daily", help="每天 HH:MM")
    schedule.set_defaults(handler=cmd_schedule)

    status = commands.add_parser("status", help="查看状态")
    status.add_argument("--json", action="store_true")
    status.set_defaults(handler=cmd_status)

    run = commands.add_parser("run", help="在前台运行（服务就是用它启动的）")
    run.add_argument("--verbose", action="store_true")
    run.set_defaults(handler=cmd_run)

    svc = commands.add_parser("service", help="后台服务")
    svc.add_argument("action", choices=("install", "uninstall", "status"))
    svc.set_defaults(handler=cmd_service)

    doctor = commands.add_parser("doctor", help="逐项检查")
    doctor.set_defaults(handler=cmd_doctor)

    disconnect = commands.add_parser("disconnect", help="断开并删除本机凭据")
    disconnect.set_defaults(handler=cmd_disconnect)
    return root


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    paths = Paths.default()
    if args.command == "connect" and not args.code and not args.oc_url:
        raise SystemExit("用法：oc-sprite connect https://你的-oc-地址")
    if args.command == "project" and args.action == "add" and not (args.project and args.folder):
        raise SystemExit("用法：oc-sprite project add <项目名> <文件夹>")
    if args.command == "project" and args.action == "remove" and not args.project:
        raise SystemExit("用法：oc-sprite project remove <项目名>")
    if args.command == "schedule" and args.action in {"add", "remove"} and not args.id:
        raise SystemExit("定时需要 --id")
    if args.command == "schedule" and args.action == "add" and not (args.project and args.title):
        raise SystemExit("定时需要 --project 和 --title")
    try:
        return int(args.handler(args, paths) or 0)
    except (ValueError, RuntimeError, OCError) as error:
        print(f"oc-sprite：{error}", file=sys.stderr)
        return 1


__all__ = ["build_driver", "main", "parser"]
