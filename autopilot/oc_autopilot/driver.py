"""The driver: keep each held Task's Agent session going until the Task is accepted.

One tick does, in order:

1. For every held lease: ask OC what the person wants (``check-lease``, which
   also keeps the lease alive), look at the session, and act —
   stop it when the lease ended, pass on a new direction, wake it when a
   question was answered, start the next round when a turn ended without a
   submission, or restart it when it stalled or failed.
2. Create Tasks for schedules that are due.
3. On free concurrency slots, ask OC for unattended work for this machine.

The lease stays the only authority (ADR 0155): the Autopilot never submits on the
Agent's behalf, and everything it decides about rounds and restarts is written
to the Task's timeline with ``report-progress``.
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
from pathlib import Path

from . import __version__, prompts
from .config import Config
from .engine.base import FAILED, GONE, IDLE, WAITING_INPUT, Engine, EngineError, SessionSpec
from .oc import LeaseClient, OCError
from .schedules import ScheduleRunner
from .state import Hold, State

log = logging.getLogger("oc_autopilot.driver")
REGISTER_EVERY = 600.0
ENGINE_RETRY = 60.0
CLAIM_BACKOFF = 300.0


class Driver:
    def __init__(self, config: Config, engine: Engine, clients: dict[str, LeaseClient], *,
                 state: State | None = None, save: Callable[[State], None] | None = None,
                 clock: Callable[[], float] = time.monotonic, schedules: ScheduleRunner | None = None,
                 mcp_token: str = "", wall_clock: Callable[[], float] = time.time,
                 worktree_root: Path | None = None) -> None:
        self.config = config
        self.engine = engine
        #: A lease client per Agent kind; which of them work now is ``active``.
        self.clients = dict(clients)
        self.active: list[str] = []
        self.state = state or State()
        self._save = save or (lambda _state: None)
        self.clock = clock
        self.wall_clock = wall_clock
        self.schedules = schedules
        self.mcp_token = mcp_token
        self.worktree_root = worktree_root
        self._next_claim = 0.0
        self._next_register = 0.0
        self._claim_paused_until = 0.0
        self._engine_ready = False
        self._next_engine_try = 0.0
        self._recovered = False

    # ------------------------------------------------------------ helpers
    @property
    def grace(self) -> float:
        """How long a just-sent message may take before the session looks busy."""

        return max(3.0 * self.config.poll_seconds, 15.0)

    @property
    def stall_seconds(self) -> float:
        return self.config.stall_minutes * 60.0

    def _report(self, hold: Hold, text: str) -> None:
        try:
            self.clients[hold.agent].report(hold.token, text)
        except OCError as error:
            log.warning("向 OC 汇报失败（%s）：%s", hold.task_ref, error)

    def _stop_session(self, hold: Hold) -> None:
        if hold.session:
            try:
                self.engine.stop(hold.session)
            except EngineError as error:
                log.warning("停止会话 %s 失败：%s", hold.session, error)
        hold.session = ""

    def _drop(self, hold: Hold) -> None:
        if hold in self.state.holds:
            self.state.holds.remove(hold)
        self.state.task_started_at.pop(hold.lease_id, None)

    def busy_slots(self) -> set[int]:
        return {hold.slot for hold in self.state.holds}

    def _refresh_daily_budget(self) -> None:
        day = time.strftime("%Y-%m-%d", time.localtime(self.wall_clock()))
        if self.state.budget_day != day:
            self.state.budget_day, self.state.tasks_started = day, 0

    def _has_daily_budget(self) -> bool:
        self._refresh_daily_budget()
        return self.state.tasks_started < self.config.max_tasks_per_day

    # ------------------------------------------------------------ presence
    def refresh_agents(self) -> dict[str, str]:
        """Which Agents to drive: what the local Host reports ready, within the allowlist."""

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
        """Tell OC this machine is on call, with each Agent it can drive now."""

        problems = []
        self.refresh_agents()
        if not self.active:
            log.warning("本机没有可驱动的 Agent：请安装并登录至少一个支持的 Agent")
        summary = self.schedules.summary() if self.schedules else []
        for agent in self.active:
            client = self.clients[agent]
            try:
                client.register(label=self.config.machine_label, capacity=self.config.concurrency,
                                version=__version__, projects=sorted(self.config.projects),
                                schedules=summary)
            except OCError as error:
                problems.append(f"{agent}: {error}")
                log.warning("向 OC 登记 %s 失败：%s", agent, error)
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
            return
        if not self._recovered:
            self.recover()
        self._refresh_daily_budget()
        for hold in list(self.state.holds):
            try:
                self._supervise(hold, now)
            except EngineError as error:
                log.warning("看护 %s 时本机引擎出错：%s", hold.task_ref, error)
        if self.schedules is not None:
            self.schedules.tick()
        if now >= self._next_register:
            self.register()
            self._next_register = now + REGISTER_EVERY
        if now >= self._next_claim and now >= self._claim_paused_until:
            self._claim_free(now)
            self._next_claim = now + self.config.claim_seconds
        self._save(self.state)

    def run(self, stop: threading.Event) -> None:
        log.info("OC 自动驾驶 %s 在 %s 上运行，连接 %s", __version__, self.config.machine_label,
                 self.config.oc_url)
        while not stop.is_set():
            try:
                self.tick()
            except Exception:  # one bad tick must not end the service
                log.exception("这一轮出错，下一轮继续")
            stop.wait(self.config.poll_seconds)
        self.shutdown()

    def shutdown(self) -> None:
        """Hand every held Task back so another machine (or this one later) can take it."""

        for hold in list(self.state.holds):
            self._stop_session(hold)
            try:
                self.clients[hold.agent].release(
                    hold.token, f"OC 自动驾驶在 {self.config.machine_label} 上停止运行，任务交回", blocked=False)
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
                status = client.check(hold.token)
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
                self._restart(hold, "自动驾驶重启后原会话已不在", now=now, count=False)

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
                    except OCError as error:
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
            client.release(str(lease.get("token")), "这台机器没有为该项目配置文件夹", blocked=False)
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
            return False
        attempt = lease.get("attempt_no") or 1
        branch = self._branch(project, str(task.get("id")), attempt, folder)
        try:
            workspace = self._prepare_worktree(folder, branch)
        except EngineError as error:
            log.error("为 %s 准备隔离工作区失败：%s", task.get("ref") or task.get("id"), error)
            client.release(str(lease.get("token")),
                           f"自动驾驶在 {self.config.machine_label} 上无法准备隔离工作区：{error}"[:480],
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
            client.release(hold.token, f"自动驾驶在 {self.config.machine_label} 上无法开会话：{error}"[:480],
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
        self._report(hold, f"OC 自动驾驶在 {self.config.machine_label} 上开工（{agent}，第 1 轮）")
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
        ))

    # ---------------------------------------------------------- supervise
    def _supervise(self, hold: Hold, now: float) -> None:
        client = self.clients.get(hold.agent)
        if client is None:
            self._drop(hold)
            return
        try:
            status = client.check(hold.token)
        except OCError as error:
            if not error.reachable:
                log.warning("暂时连不上 OC，会话继续：%s", error)
                return
            self._end(hold, f"OC 不再认这份租约：{error}")
            return
        if not status.get("ok"):
            self._end(hold, f"租约已结束（{status.get('state')}）")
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
            hold.waiting, hold.answer_nudged, hold.activity_at = True, False, now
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
        if session is None or session.status in {FAILED, GONE}:
            why = "会话意外结束"
            if session is not None and session.detail and session.detail not in {"failed", "gone"}:
                why += f"（{session.detail}）"
            self._restart(hold, why, now=now)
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
            why = ("会话在等权限确认，无人值守下没人能答" if session.status == WAITING_INPUT
                   else f"会话超过 {self.config.stall_minutes} 分钟没有动静")
            self._restart(hold, why, now=now)

    def _restart(self, hold: Hold, why: str, *, now: float, count: bool = True) -> None:
        self._stop_session(hold)
        if count and hold.restarts >= self.config.max_restarts:
            self._give_up(hold, f"{why}；已重开 {hold.restarts} 次仍不行，交给人处理", blocked=True)
            return
        if count:
            hold.restarts += 1
        note = (f"{why}，自动驾驶已停掉上一个会话并开了这个新会话。请先调用 report-progress 看当前指令，"
                "并检查工作目录里已有的改动，接着完成任务。")
        try:
            hold.session = self._open(hold, restart_note=note)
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
        log.warning("放弃 %s：%s", hold.task_ref, reason)
        self._drop(hold)

    def _end(self, hold: Hold, reason: str) -> None:
        self._stop_session(hold)
        log.info("结束 %s：%s", hold.task_ref, reason)
        self._drop(hold)


__all__ = ["Driver"]
