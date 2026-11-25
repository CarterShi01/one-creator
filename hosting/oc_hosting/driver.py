"""The driver: keep each held Task's Agent session going until the Task is accepted.

One tick does, in order:

1. For every held lease: know what the person wants (``check-lease``, which
   also keeps the lease alive), look at the session, and act —
   stop it when the lease ended, pass on a new direction, answer or relay an
   Agent's permission request, wake it when a question was answered, start the
   next round when a turn ended without a submission, or restart it when it
   stalled or failed.
2. On free concurrency slots, ask OC for hosted work for this computer.

Looking after local sessions happens every tick; asking OC does not (ADR 0173).
With a live wake stream, ``next-task`` is asked when OC says there is work, a
slot just freed, the person's next schedule is due, or the fallback interval
passed; ``check-lease`` when OC says that lease changed, at the renewal pace,
or when the session reaches a point where hosting must decide. Without the
stream (an older OC, or while reconnecting) hosting asks as it always did.

The lease stays the only authority: hosting never submits on the Agent's
behalf, and everything it decides about rounds, restarts and confirmations is
written to the Task's timeline with ``report-progress``.
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
import shutil
import subprocess
import threading
import time
from collections.abc import Callable
from pathlib import Path, PurePath

from . import __version__, prompts
from .config import Config
from .engine.base import (FAILED, GONE, IDLE, NEEDS_AUTH, RUNNING, WAITING_INPUT, Engine,
                          EngineError, SessionSpec)
from .engine.acp_protocol import is_oc_tool, option_for
from .oc import LeaseClient, OCError
from .state import Hold, State
from .wake import WakeSignals

log = logging.getLogger("oc_hosting.driver")
REGISTER_EVERY = 600.0
ENGINE_RETRY = 60.0
CLAIM_BACKOFF = 300.0
#: With a live wake stream, the longest hosting waits before asking for work anyway.
FALLBACK_CLAIM = 1800.0

#: The three answers a person can give to a permission request in OC.
PERMISSION_OPTIONS = ["allow_once", "allow_always", "reject"]
#: Tool kinds that only look (or think) and may go ahead under ``project-files``.
_LOOKING = {"read", "search", "think"}
#: Tool kinds that change files and may go ahead under ``project-files`` when
#: every location they name is inside the working folder.
_EDITING = {"edit"}

#: Why hosting cannot take work right now: a closed set the page words.
NO_AGENT_READY, NO_PROJECT_FOLDER, OC_UNREACHABLE, DISK_LOW, DAILY_CAP = (
    "no-agent-ready", "no-project-folder", "oc-unreachable", "disk-low", "daily-cap-reached")
DEGRADED_REASONS = (NO_AGENT_READY, NO_PROJECT_FOLDER, OC_UNREACHABLE, DISK_LOW, DAILY_CAP)


def _inside(path: str, folder: str) -> bool:
    try:
        target = Path(path) if Path(path).is_absolute() else Path(folder) / path
        return Path(os.path.realpath(target)).is_relative_to(Path(os.path.realpath(folder)))
    except (OSError, ValueError):
        return False


def auto_answer(level: str, request: dict, workspace: str) -> bool:
    """Whether the local confirmation level lets this request go ahead without the person."""

    if level == "never" or is_oc_tool(request):
        return True
    if level != "project-files":
        return False
    kind = request.get("kind")
    locations = [str(item) for item in request.get("locations") or ()]
    if kind in _LOOKING:
        return all(_inside(item, workspace) for item in locations)
    if kind in _EDITING:
        return bool(locations) and all(_inside(item, workspace) for item in locations)
    return False


class Driver:
    def __init__(self, config: Config, engine: Engine, clients: dict[str, LeaseClient], *,
                 state: State | None = None, save: Callable[[State], None] | None = None,
                 clock: Callable[[], float] = time.monotonic,
                 mcp_token: str = "", wall_clock: Callable[[], float] = time.time,
                 worktree_root: Path | None = None,
                 on_state: Callable[[str, str | None], None] | None = None,
                 wake: WakeSignals | None = None) -> None:
        self.config = config
        self.engine = engine
        #: A lease client per Agent kind; which of them work now is ``active``.
        self.clients = dict(clients)
        self.active: list[str] = []
        self.state = state or State()
        self._save = save or (lambda _state: None)
        self.clock = clock
        self.wall_clock = wall_clock
        self.mcp_token = mcp_token
        self.worktree_root = worktree_root
        self._on_state = on_state or (lambda _state, _reason: None)
        self._said: tuple[str, str | None] | None = None
        self._next_claim = 0.0
        self._next_register = 0.0
        self._claim_paused_until = 0.0
        self._disk_low = False
        self._oc_unreachable = False
        self._engine_ready = False
        self._next_engine_try = 0.0
        self._recovered = False
        #: What OC said about OC side of things, kept between asks (ADR 0173).
        self.wake = wake
        self._statuses: dict[str, tuple[dict, float]] = {}
        self._lease_due: set[str] = set()
        self._last_claim = float("-inf")
        self._slot_freed = False
        self._schedule_due: float | None = None

    # ------------------------------------------------------------ helpers
    @property
    def grace(self) -> float:
        """How long a just-sent message may take before the session looks busy."""

        return max(3.0 * self.config.poll_seconds, 15.0)

    @property
    def stall_seconds(self) -> float:
        return self.config.stall_minutes * 60.0

    def _report(self, hold: Hold, text: str) -> dict:
        # Hosting changed the lease itself: read it anew next time.
        self._statuses.pop(hold.lease_id, None)
        try:
            return self.clients[hold.agent].report(
                hold.token, text, session=self._session_report(hold)) or {}
        except OCError as error:
            log.warning("向 OC 汇报失败（%s）：%s", hold.task_ref, error)
            return {}

    def _session_report(self, hold: Hold) -> dict | None:
        """The safe OC projection of one local engine Session."""

        if not hold.session:
            return None
        try:
            state = self.engine.state(hold.session)
        except EngineError:
            return None
        opaque = hashlib.sha256(
            f"{hold.lease_id}\0{hold.session}".encode("utf-8")
        ).hexdigest()[:24]
        return {
            "session_ref": "hs_" + opaque,
            "state": state.status,
            "activity": str(state.activity or "")[:300],
            "round": hold.round,
            "restart_count": hold.restarts,
        }

    def _stop_session(self, hold: Hold) -> None:
        if hold.session:
            try:
                self.engine.stop(hold.session)
            except EngineError as error:
                log.warning("停止会话 %s 失败：%s", hold.session, error)
        hold.session = ""
        hold.permission = {}

    def _drop(self, hold: Hold) -> None:
        if hold in self.state.holds:
            self.state.holds.remove(hold)
            self._slot_freed = True
        self._statuses.pop(hold.lease_id, None)
        self.state.task_started_at.pop(hold.lease_id, None)
        forget = getattr(self.engine, "forget", None)
        if forget is not None:
            forget({"oc.lease": hold.lease_id})

    def busy_slots(self) -> set[int]:
        return {hold.slot for hold in self.state.holds}

    def _refresh_daily_budget(self) -> None:
        day = time.strftime("%Y-%m-%d", time.localtime(self.wall_clock()))
        if self.state.budget_day != day:
            self.state.budget_day, self.state.tasks_started = day, 0

    def _has_daily_budget(self) -> bool:
        self._refresh_daily_budget()
        return self.state.tasks_started < self.config.max_tasks_per_day

    # -------------------------------------------------------------- state
    def condition(self) -> tuple[str, str | None]:
        """What the component says about itself now: ``ready`` or ``degraded`` with a reason."""

        if not self._engine_ready:
            return "degraded", NO_AGENT_READY
        if self._oc_unreachable or (self.wake is not None and self.wake.unreachable):
            return "degraded", OC_UNREACHABLE
        if not self.active:
            return "degraded", NO_AGENT_READY
        if not self.config.projects:
            return "degraded", NO_PROJECT_FOLDER
        if self._disk_low:
            return "degraded", DISK_LOW
        if not self._has_daily_budget():
            return "degraded", DAILY_CAP
        return "ready", None

    def say(self, state: str, reason: str | None = None) -> None:
        """Tell the application once per change; it shows only what was said."""

        if self._said == (state, reason):
            return
        self._said = (state, reason)
        try:
            self._on_state(state, reason)
        except Exception:  # noqa: BLE001 - a closed pipe must not stop the work
            log.debug("state line not delivered", exc_info=True)

    # ------------------------------------------------------------ presence
    def refresh_agents(self) -> dict[str, str]:
        """Which Agents to drive: those the engine reports ready, within the allowlist."""

        try:
            report = self.engine.agents()
        except EngineError as error:
            log.warning("读不到本机 Agent 状态：%s", error)
            return {}
        allowed = set(self.config.agents) or set(self.clients)
        self.active = [agent for agent in self.clients
                       if agent in allowed and report.get(agent) == "ready"]
        return report

    def register(self) -> list[str]:
        """Tell OC this computer is on call, with each Agent it can drive now."""

        problems = []
        self.refresh_agents()
        if not self.active:
            log.warning("本机没有可驱动的 Agent：请安装并登录至少一个支持的 Agent")
        unreachable = False
        for agent in self.active:
            client = self.clients[agent]
            try:
                client.register(label=self.config.machine_label, capacity=self.config.concurrency,
                                version=__version__, projects=sorted(self.config.projects))
            except OCError as error:
                unreachable = unreachable or not error.reachable
                problems.append(f"{agent}: {error}")
                log.warning("向 OC 登记 %s 失败：%s", agent, error)
        if self.active:
            self._oc_unreachable = unreachable
        return problems

    # ------------------------------------------------------------- engine
    def _ensure_engine(self, now: float) -> bool:
        if self._engine_ready:
            return True
        if now < self._next_engine_try:
            return False
        try:
            self.engine.ensure_ready()
        except EngineError as error:
            log.error("本机引擎不可用：%s（%d 秒后重试）", error, int(ENGINE_RETRY))
            self._next_engine_try = now + ENGINE_RETRY
            return False
        self._engine_ready = True
        return True

    # --------------------------------------------------------------- tick
    def tick(self) -> None:
        now = self.clock()
        if not self._ensure_engine(now):
            self.say(*self.condition())
            return
        if not self._recovered:
            self.recover()
        self._refresh_daily_budget()
        if self.wake is not None:
            changed, everything = self.wake.take_leases()
            self._lease_due |= changed
            if everything:
                self._statuses.clear()
        for hold in list(self.state.holds):
            try:
                self._supervise(hold, now)
            except EngineError as error:
                log.warning("看护 %s 时本机引擎出错：%s", hold.task_ref, error)
        if now >= self._next_register:
            self.register()
            self._next_register = now + REGISTER_EVERY
        if now >= self._claim_paused_until:
            self._disk_low = False
        if now >= self._claim_paused_until and self._claim_due(now):
            self._slot_freed = False
            self._last_claim = now
            self._claim_free(now)
            self._next_claim = now + self.config.claim_seconds
        self._save(self.state)
        self.say(*self.condition())

    def run(self, stop: threading.Event) -> None:
        log.info("托管 %s 在 %s 上运行，连接 %s", __version__, self.config.machine_label,
                 self.config.oc_url)
        while not stop.is_set():
            try:
                self.tick()
            except Exception:  # one bad tick must not end the service
                log.exception("这一轮出错，下一轮继续")
            if self.wake is not None:
                self.wake.wait(self.config.poll_seconds, stop)  # a wake ends the pause early
            else:
                stop.wait(self.config.poll_seconds)
        self.say("stopping", None)
        self.shutdown()

    def shutdown(self) -> None:
        """Hand every held Task back so another computer (or this one later) can take it."""

        for hold in list(self.state.holds):
            self._stop_session(hold)
            try:
                self.clients[hold.agent].release(
                    hold.token, f"{self.config.machine_label} 停止了托管，任务交回", blocked=False)
            except (OCError, KeyError) as error:
                log.warning("交回 %s 失败：%s", hold.task_ref, error)
            self._drop(hold)
        self._save(self.state)

    # ------------------------------------------------------------ recover
    def recover(self) -> None:
        """After a restart, keep supervising what is still held and drop the rest."""

        self._recovered = True
        now = self.clock()
        for hold in list(self.state.holds):
            client = self.clients.get(hold.agent)
            if client is None:
                self._drop(hold)
                continue
            try:
                status = client.check(hold.token, session=self._session_report(hold))
            except OCError as error:
                if not error.reachable:
                    continue
                status = {"ok": False}
            if not status.get("ok"):
                self._stop_session(hold)
                self._drop(hold)
                continue
            hold.activity_at, hold.sent_at = now, 0.0
            if self.state.task_started_at.get(hold.lease_id, 0) <= 0:
                self.state.task_started_at[hold.lease_id] = self.wall_clock()
            if not hold.session or self.engine.state(hold.session).status == GONE:
                hold.session = ""
                self._restart(hold, "托管重启后原会话已不在",
                              "Hosting restarted on this computer and the earlier session was gone",
                              now=now, count=False)

    # -------------------------------------------------------------- claim
    def _claim_free(self, now: float) -> None:
        if not self._has_daily_budget():
            return
        free = [slot for slot in range(self.config.concurrency) if slot not in self.busy_slots()]
        for slot in free:
            if not self._has_daily_budget():
                break
            attempts = 0
            for agent in self.active:
                client = self.clients[agent]
                while attempts < 3:
                    attempts += 1
                    try:
                        answer = client.next_task(slot)
                        self._reached()
                        self._note_schedule(answer, now)
                    except OCError as error:
                        self._oc_unreachable = not error.reachable
                        log.warning("向 OC 领任务失败：%s", error)
                        return
                    work = answer.get("work") if isinstance(answer, dict) else None
                    if not work:
                        break
                    if self._start(agent, slot, work, now):
                        break
                    if now < self._claim_paused_until:
                        return
                if slot in self.busy_slots():
                    break

    def _branch(self, project: str, task_id: str, attempt: object, folder: str) -> str:
        mode = self.config.worktrees
        if mode == "off" or (mode == "auto" and self.config.concurrency <= 1):
            return ""
        if not (Path(folder) / ".git").exists():
            return ""
        name = re.sub(r"[^A-Za-z0-9._-]+", "-", f"oc/{project}-{task_id}-a{attempt}")
        return name.strip("-")[:100]

    @staticmethod
    def _git(folder: Path, *arguments: str, allowed: tuple[int, ...] = (0,)) -> subprocess.CompletedProcess:
        """Run one non-interactive local Git command and turn failures into an engine error."""

        try:
            result = subprocess.run(
                ["git", "-C", str(folder), *arguments], capture_output=True, timeout=120,
                env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise EngineError(f"无法准备隔离工作区：{error}") from None
        if result.returncode not in allowed:
            detail = (result.stderr or result.stdout).decode("utf-8", errors="replace").strip()
            raise EngineError(f"Git {' '.join(arguments[:2])} 失败：{detail[-320:] or result.returncode}")
        return result

    @classmethod
    def _worktrees(cls, source: Path) -> list[tuple[Path, str]]:
        """Return registered worktree paths and their full branch refs."""

        raw = cls._git(source, "worktree", "list", "--porcelain", "-z").stdout
        rows: list[tuple[Path, str]] = []
        path: Path | None = None
        branch = ""
        for field in raw.split(b"\0"):
            if not field:
                if path is not None:
                    rows.append((path, branch))
                path, branch = None, ""
            elif field.startswith(b"worktree "):
                path = Path(field[len(b"worktree "):].decode("utf-8", errors="surrogateescape"))
            elif field.startswith(b"branch "):
                branch = field[len(b"branch "):].decode("utf-8", errors="replace")
        if path is not None:
            rows.append((path, branch))
        return rows

    @staticmethod
    def _private_dir(path: Path) -> None:
        if path.is_symlink():
            raise EngineError(f"隔离工作区目录不能是符号链接：{path}")
        try:
            path.mkdir(parents=True, mode=0o700, exist_ok=True)
            if not path.is_dir():
                raise OSError("不是目录")
            path.chmod(0o700)
        except OSError as error:
            raise EngineError(f"无法创建隔离工作区目录 {path}：{error}") from None

    def _prepare_worktree(self, source_folder: str, branch: str) -> str:
        """Create or safely reuse the deterministic local worktree for one Task attempt."""

        if not branch:
            return source_folder
        if self.worktree_root is None:
            raise EngineError("启用了 Git 隔离工作区，但没有配置本机工作区根目录")
        try:
            source = Path(source_folder).resolve(strict=True)
        except OSError as error:
            raise EngineError(f"项目目录不可用：{error}") from None
        if not source.is_dir() or not (source / ".git").exists():
            raise EngineError(f"项目不是可创建隔离工作区的 Git 仓库：{source}")

        root = Path(self.worktree_root).expanduser()
        self._private_dir(root)
        root = root.resolve(strict=True)
        repository = root / hashlib.sha256(str(source).encode("utf-8")).hexdigest()[:16]
        self._private_dir(repository)
        target = repository / branch
        target_resolved = target.resolve(strict=False)
        try:
            target_resolved.relative_to(root)
        except ValueError:
            raise EngineError(f"隔离工作区越过了本机托管目录：{target}") from None

        full_ref = "refs/heads/" + branch
        registered = self._worktrees(source)
        branch_paths = [path.resolve(strict=False) for path, ref in registered if ref == full_ref]
        if branch_paths:
            if len(branch_paths) != 1 or branch_paths[0] != target_resolved:
                raise EngineError(f"任务分支 {branch} 已在非托管位置签出，拒绝接管")
            if target.is_symlink() or not target.is_dir():
                raise EngineError(f"已登记的隔离工作区不可用：{target}")
            return str(target_resolved)

        if target.exists() or target.is_symlink():
            raise EngineError(f"隔离工作区路径已存在但未由 Git 登记，拒绝覆盖：{target}")
        exists = self._git(source, "show-ref", "--verify", "--quiet", full_ref,
                           allowed=(0, 1)).returncode == 0
        arguments = (["worktree", "add", str(target), branch] if exists else
                     ["worktree", "add", "-b", branch, str(target), "HEAD"])
        self._git(source, *arguments)

        matches = [(path.resolve(strict=False), ref) for path, ref in self._worktrees(source)
                   if path.resolve(strict=False) == target_resolved]
        if matches != [(target_resolved, full_ref)] or not target.is_dir():
            raise EngineError(f"Git 没有按预期登记隔离工作区：{target}")
        return str(target_resolved)


    def _start(self, agent: str, slot: int, work: dict, now: float) -> bool:
        lease, task = work.get("lease") or {}, work.get("task") or {}
        project = str(task.get("project") or "")
        client = self.clients[agent]
        folder = self.config.projects.get(project)
        if not folder:
            client.release(str(lease.get("token")), "这台电脑没有为该项目配置文件夹", blocked=False)
            return False
        try:
            free_bytes = shutil.disk_usage(folder).free
        except OSError as error:
            client.release(str(lease.get("token")), f"无法检查项目磁盘空间：{error}"[:480], blocked=False)
            self._claim_paused_until = now + CLAIM_BACKOFF
            return False
        minimum = self.config.min_free_disk_gb * 1024**3
        if free_bytes < minimum:
            client.release(str(lease.get("token")),
                           f"项目磁盘可用空间不足 {self.config.min_free_disk_gb} GB，任务暂不执行",
                           blocked=False)
            self._claim_paused_until = now + CLAIM_BACKOFF
            self._disk_low = True
            return False
        attempt = lease.get("attempt_no") or 1
        branch = self._branch(project, str(task.get("id")), attempt, folder)
        try:
            workspace = self._prepare_worktree(folder, branch)
        except EngineError as error:
            log.error("为 %s 准备隔离工作区失败：%s", task.get("ref") or task.get("id"), error)
            client.release(str(lease.get("token")),
                           f"{self.config.machine_label} 无法准备隔离工作区：{error}"[:480],
                           blocked=False)
            self._claim_paused_until = now + CLAIM_BACKOFF
            return False
        hold = Hold(
            agent=agent, slot=slot, lease_id=str(lease.get("lease_id")), token=str(lease.get("token")),
            project=project, task_id=str(task.get("id")), task_ref=str(task.get("ref") or task.get("id")),
            title=str(task.get("title") or ""), workspace=workspace, work=work,
            control_revision=int((work.get("control") or {}).get("revision") or 0),
            note=str((work.get("control") or {}).get("note") or ""),
            activity_at=now, sent_at=now,
        )
        try:
            hold.session = self._open(hold, restart_note="")
        except EngineError as error:
            log.error("为 %s 开会话失败：%s", hold.task_ref, error)
            client.release(hold.token, f"{self.config.machine_label} 无法开会话：{error}"[:480],
                           blocked=False)
            self._claim_paused_until = now + CLAIM_BACKOFF
            self._engine_ready = False
            return False
        hold.activity = self._activity(hold)
        self.state.holds.append(hold)
        self.state.task_started_at[hold.lease_id] = self.wall_clock()
        self._refresh_daily_budget()
        self.state.tasks_started += 1
        # Persist the lease and budget before any further Agent activity. A
        # process crash must not make the same daily allowance available again.
        self._save(self.state)
        self._report(hold, f"{self.config.machine_label} 开始托管这个任务（{agent}，第 1 轮）")
        log.info("开始 %s：%s", hold.task_ref, hold.title)
        return True

    def _activity(self, hold: Hold) -> str:
        try:
            return self.engine.state(hold.session).activity if hold.session else ""
        except EngineError:
            return ""

    def _open(self, hold: Hold, *, restart_note: str) -> str:
        return self.engine.open(SessionSpec(
            agent=hold.agent, workspace=hold.workspace,
            title=f"OC {hold.task_ref} {hold.title}"[:200],
            first_message=prompts.first_message(hold.work, machine_label=self.config.machine_label,
                                                 restart_note=restart_note),
            mcp_url=self.config.oc_url.rstrip("/") + "/mcp",
            mcp_token=self.mcp_token,
            labels={"oc.lease": hold.lease_id, "oc.task": hold.task_ref},
            ask_permissions=self.config.confirm != "never",
        ))

    # -------------------------------------------------------- permissions
    def _permission(self, hold: Hold, session, now: float) -> bool:
        """Handle a pending permission request; True when this tick is done with the hold."""

        request = session.request or {}
        request_id = str(request.get("id") or "")
        if not request_id:
            return False
        if hold.permission.get("request") == request_id:
            # Already asked; the answer arrives through the lease. Waiting is not a stall.
            hold.activity_at = now
            return True
        if auto_answer(self.config.confirm, request, hold.workspace):
            self.engine.answer(hold.session, request_id, option_for(request.get("options") or [],
                                                                    "allow_once") or "")
            hold.activity_at = now
            return True
        tool = {"kind": str(request.get("kind") or "other"), "title": str(request.get("title") or "")[:300]}
        try:
            self._statuses.pop(hold.lease_id, None)
            asked = self.clients[hold.agent].ask_permission(
                hold.token, f"{hold.agent} 想{tool['title'] or tool['kind']}", tool=tool,
                options=list(PERMISSION_OPTIONS))
        except OCError as error:
            log.warning("向 OC 转达权限确认失败（%s）：%s", hold.task_ref, error)
            hold.activity_at = now
            return True
        hold.permission = {"request": request_id, "question": str(asked.get("question_id") or "")}
        hold.activity_at = now
        if asked.get("asked") is False and isinstance(asked.get("answer"), dict):
            # An earlier answer was waiting; it belongs to this request now.
            self._apply_permission(hold, session, str(asked["answer"].get("text") or ""))
        return True

    def _apply_permission(self, hold: Hold, session, answer: str) -> None:
        request = (session.request if session is not None else None) or {}
        request_id = hold.permission.get("request")
        hold.permission = {}
        if not request_id or str(request.get("id") or "") != request_id:
            return
        choice = answer.strip() if answer.strip() in PERMISSION_OPTIONS else "reject"
        option = option_for(request.get("options") or [], choice) or ""
        self.engine.answer(hold.session, request_id, option)
        words = {"allow_once": "允许一次", "allow_always": "这个会话里始终允许", "reject": "拒绝"}[choice]
        self._report(hold, f"已按你的确认继续：{words}")

    # ------------------------------------------------------- asking OC
    def _reached(self) -> None:
        self._oc_unreachable = False
        if self.wake is not None:
            self.wake.reachable()

    def _claim_due(self, now: float) -> bool:
        """Whether to ask OC for work now; without a live wake stream, every claim interval."""

        if self.wake is None or not self.wake.live:
            return now >= self._next_claim
        due = self.wake.take_work() or self._slot_freed
        if self._schedule_due is not None and now >= self._schedule_due:
            self._schedule_due, due = None, True
        return due or now - self._last_claim >= FALLBACK_CLAIM

    def _note_schedule(self, answer: object, now: float) -> None:
        """Keep the time of the person's next schedule; OC settles it when hosting asks then."""

        due = answer.get("next_due_at") if isinstance(answer, dict) else None
        if not isinstance(due, str) or not due:
            return
        try:
            from datetime import datetime
            at = datetime.fromisoformat(due.replace("Z", "+00:00")).timestamp()
        except ValueError:
            return
        self._schedule_due = now + max(0.0, at - self.wall_clock())

    def _renew_every(self, hold: Hold) -> float:
        lease = hold.work.get("lease") if isinstance(hold.work.get("lease"), dict) else {}
        try:
            report_every = float(lease.get("report_every_seconds") or 300)
        except (TypeError, ValueError):
            report_every = 300.0
        return max(30.0, report_every / 2)

    def _lease_status(self, hold: Hold, client: LeaseClient, now: float) -> dict:
        """What the person wants for this lease: asked anew only when it may have changed."""

        cached = self._statuses.get(hold.lease_id)
        if cached is not None and not self._must_check(hold, cached, now):
            return cached[0]
        self._lease_due.discard(hold.task_id)
        status = client.check(hold.token, session=self._session_report(hold))
        self._statuses[hold.lease_id] = (status, now)
        return status

    def _must_check(self, hold: Hold, cached: tuple[dict, float], now: float) -> bool:
        status, checked_at = cached
        if self.wake is None or not self.wake.live or hold.task_id in self._lease_due:
            return True
        if now - checked_at >= self._renew_every(hold):
            return True
        control = status.get("control") or {}
        if status.get("state") != "active" or control.get("desired") == "pause":
            # Waiting for an answer or paused: the answer or resume arrives as a wake.
            return False
        # Hosting is about to decide (next round, restart, relay): decide on fresh facts.
        session = self.engine.state(hold.session) if hold.session else None
        return session is None or session.status != RUNNING

    # ---------------------------------------------------------- supervise
    def _supervise(self, hold: Hold, now: float) -> None:
        client = self.clients.get(hold.agent)
        if client is None:
            self._drop(hold)
            return
        try:
            status = self._lease_status(hold, client, now)
        except OCError as error:
            if not error.reachable:
                self._oc_unreachable = True
                log.warning("暂时连不上 OC，会话继续：%s", error)
                return
            self._end(hold, f"OC 不再认这份租约：{error}")
            return
        self._reached()
        if not status.get("ok"):
            reason = f"租约已结束（{status.get('state')}）"
            if hold.permission:
                reason = "等你确认超时，" + reason
            self._end(hold, reason)
            return
        started_at = self.state.task_started_at.get(hold.lease_id, 0)
        elapsed = max(0.0, self.wall_clock() - started_at) if started_at else 0.0
        if elapsed > self.config.max_task_minutes * 60:
            self._give_up(hold,
                          f"任务已运行超过本机 {self.config.max_task_minutes} 分钟预算，交给人处理",
                          blocked=True)
            return
        control = status.get("control") or {}
        revision = int(control.get("revision") or 0)
        if revision > hold.control_revision:
            note = str(control.get("note") or "")
            if note and note != hold.note and hold.session:
                self.engine.send(hold.session, prompts.steer_message(note))
                hold.sent_at = hold.activity_at = now
            hold.note, hold.control_revision = note, revision
        session = self.engine.state(hold.session) if hold.session else None
        if session is not None and session.activity != hold.activity:
            hold.activity, hold.activity_at = session.activity, now
        if status.get("state") == "waiting_human":
            if not hold.waiting and hold.permission:
                self._report(hold, "在等你确认：" + str((session.request or {}).get("title") or "")
                             if session is not None else "在等你确认")
            hold.waiting, hold.answer_nudged, hold.activity_at = True, False, now
            return
        if hold.permission:
            # The person answered the relayed permission request (or the wait ended).
            reply = self._report(hold, "收到你的确认") if status.get("answer_pending") or hold.waiting else {}
            answer = (reply.get("answer") or {}) if isinstance(reply.get("answer"), dict) else {}
            if answer.get("text") is not None or hold.waiting:
                hold.waiting, hold.answer_nudged = False, True
                self._apply_permission(hold, session, str(answer.get("text") or ""))
                hold.activity_at = now
                return
        if (session is not None and session.status == WAITING_INPUT and session.request
                and control.get("desired") != "pause"):
            if self._permission(hold, session, now):
                return
        idle = session is not None and session.status == IDLE
        answered = hold.waiting or (status.get("answer_pending") and not hold.answer_nudged)
        if answered and idle and now - hold.sent_at >= self.grace:
            # The question was answered while the session sat idle: wake it once.
            hold.waiting, hold.answer_nudged = False, True
            self.engine.send(hold.session, prompts.answered_message())
            hold.sent_at = hold.activity_at = now
            return
        hold.waiting = False
        if control.get("desired") == "pause":
            hold.activity_at = now
            return
        if session is not None and session.status == FAILED and session.detail == NEEDS_AUTH:
            # Restarting cannot sign the Agent in; the person has to.
            self._give_up(hold, f"{hold.agent} 需要在这台电脑上重新登录，任务交回", blocked=False)
            self._next_register = 0.0
            return
        if session is None or session.status in {FAILED, GONE}:
            why, why_en = "会话意外结束", "The session ended unexpectedly"
            if session is not None and session.detail and session.detail not in {"failed", "gone"}:
                why += f"（{session.detail}）"
                why_en += f" ({session.detail})"
            self._restart(hold, why, why_en, now=now)
            return
        if idle:
            if now - hold.sent_at < self.grace:
                return
            if hold.round >= self.config.max_rounds:
                self._give_up(hold, f"已经发动 {hold.round} 轮仍未提交，交给人处理", blocked=True)
                return
            hold.round += 1
            self.engine.send(hold.session, prompts.continue_message(hold.round, self.config.max_rounds))
            hold.sent_at = hold.activity_at = now
            self._report(hold, f"上一轮结束但未提交，开始第 {hold.round} 轮")
            return
        if now - hold.activity_at > self.stall_seconds:
            self._restart(hold, f"会话超过 {self.config.stall_minutes} 分钟没有动静",
                          f"The session showed no activity for {self.config.stall_minutes} minutes",
                          now=now)

    def _restart(self, hold: Hold, why: str, why_en: str, *, now: float, count: bool = True) -> None:
        self._stop_session(hold)
        if count and hold.restarts >= self.config.max_restarts:
            self._give_up(hold, f"{why}；已重开 {hold.restarts} 次仍不行，交给人处理", blocked=True)
            return
        if count:
            hold.restarts += 1
        try:
            hold.session = self._open(hold, restart_note=prompts.restart_note(why_en))
        except EngineError as error:
            self._give_up(hold, f"{why}；重开会话失败：{error}"[:480], blocked=False)
            self._engine_ready = False
            return
        hold.activity, hold.activity_at, hold.sent_at = self._activity(hold), now, now
        self._report(hold, f"{why}，已重开会话（第 {hold.restarts} 次）" if count else f"{why}，已重开会话")

    def _give_up(self, hold: Hold, reason: str, *, blocked: bool) -> None:
        self._stop_session(hold)
        try:
            self.clients[hold.agent].release(hold.token, reason, blocked=blocked)
        except OCError as error:
            log.warning("交回 %s 失败：%s", hold.task_ref, error)
        log.warning("交回 %s：%s", hold.task_ref, reason)
        self._drop(hold)

    def _end(self, hold: Hold, reason: str) -> None:
        self._stop_session(hold)
        log.info("结束 %s：%s", hold.task_ref, reason)
        self._drop(hold)


__all__ = ["DEGRADED_REASONS", "Driver", "PERMISSION_OPTIONS", "auto_answer"]
