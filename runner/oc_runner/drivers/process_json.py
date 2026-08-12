"""Official non-interactive CLI Driver for a machine's existing login state.

This is not terminal automation. Claude Code's ``-p --output-format
stream-json`` and Codex's ``exec --json`` are their machine-readable batch
interfaces. One subprocess belongs to one Card; Runner Core still owns
capacity, leases, checkpoints, workspaces, HITL projection and Brain writes.

The Driver deliberately has no shell fallback and never copies credentials.
It starts the configured executable on the same host account, strips provider
API-key environment variables by default, and therefore reuses only that
account's official CLI credential store unless the machine owner explicitly
opts into API-key auth in the lane config.
"""

from __future__ import annotations

import json
import os
import queue
import shutil
import signal
import subprocess
import threading
import time

from ..driver import DriverUnavailable, worker_context_text
from ..models import DriverDescriptor, DriverHealth
from ..runlog import RunLog


def _cfg_get(cfg, *path, default=None):
    cur = cfg
    for key in path:
        if not isinstance(cur, dict):
            return default
        cur = cur.get(key)
    return default if cur is None else cur


def _prompt(card, context, executor, recovery_answer=None):
    ctx_text = worker_context_text(context)
    title = (card.get("title") or
             (context.get("title") if isinstance(context, dict) else "") or
             card.get("id"))
    recovery = ""
    if isinstance(recovery_answer, dict):
        answer = recovery_answer.get("text") or recovery_answer.get("option_kind") or ""
        recovery = ("\nA prior unattended attempt paused for a human. The durable answer is:\n"
                    f"{answer}\nContinue from that answer; do not repeat completed side effects.\n")
    return f"""You are an OC Runner {executor} worker executing exactly one Backlog Card.

Rules:
- Work only within this Card's scope and the provided workspace.
- Do not mutate Backlog/Card control state; Runner Core writes the terminal state.
- Respect the CLI sandbox, repository rules and tool policy.
- If required information or permission is unavailable, stop safely and explain the blocker.
- Finish with a concise result and a handoff summary for downstream Cards.

Card:
- id: {card.get('id')}
- board: {card.get('board')}
- run_id: {card.get('run_id')}
- assignee: {card.get('assignee')}
- title: {title}
{recovery}
Context:
{ctx_text}
"""


def _session_id(vendor, event):
    if not isinstance(event, dict):
        return ""
    if vendor == "claude-code":
        return str(event.get("session_id") or "")
    if event.get("type") == "thread.started":
        return str(event.get("thread_id") or "")
    return ""


def _event_text(vendor, event):
    if not isinstance(event, dict):
        return ""
    if vendor == "claude-code":
        if event.get("type") == "result":
            return str(event.get("result") or "")
        message = event.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if isinstance(content, list):
            return "\n".join(str(item.get("text")) for item in content
                              if isinstance(item, dict) and item.get("type") == "text"
                              and item.get("text"))
        return ""
    item = event.get("item")
    if (event.get("type") == "item.completed" and isinstance(item, dict)
            and item.get("type") == "agent_message"):
        return str(item.get("text") or "")
    return ""


def _terminal(vendor, event, returncode=None):
    """Normalize one vendor JSON event to ``done``/``failed``/``blocked``/None."""
    if not isinstance(event, dict):
        return None
    typ = str(event.get("type") or "")
    if vendor == "claude-code" and typ == "result":
        if event.get("permission_denials"):
            return "blocked"
        return "failed" if event.get("is_error") else "done"
    if vendor == "codex":
        if typ == "turn.completed":
            return "done"
        if typ in {"turn.failed", "error"}:
            return "failed"
    if returncode is not None:
        return None if returncode == 0 else "failed"
    return None


class ProcessJsonDriver:
    def __init__(self, name, executor, vendor, binary):
        self.vendor = vendor
        self.binary = binary
        self.descriptor = DriverDescriptor(
            name=name, executor=executor, protocol="process-json-v1",
            capabilities=frozenset({"observe", "cancel", "cold-resume"}),
            runnable=True)

    def _lane(self, cfg):
        drivers = cfg.get("drivers") if isinstance(cfg, dict) else None
        lane = drivers.get(self.descriptor.name) if isinstance(drivers, dict) else None
        return lane if isinstance(lane, dict) else {}

    def configured(self, cfg):
        lane = self._lane(cfg)
        return (lane.get("enabled") is True
                and str(lane.get("transport") or "") == "process-json-v1")

    def _binary(self, cfg):
        return str(self._lane(cfg).get("binary") or self.binary).strip()

    def _env(self, cfg):
        env = dict(os.environ)
        lane = self._lane(cfg)
        if lane.get("allow_api_key") is not True:
            if self.vendor == "claude-code":
                env.pop("ANTHROPIC_API_KEY", None)
            else:
                env.pop("OPENAI_API_KEY", None)
        return env

    def _codex_sandbox_probe(self, cfg, binary):
        """Build a no-model preflight for the exact Codex sandbox lane.

        Login health alone is insufficient: Ubuntu/AppArmor or a container
        runtime can reject bubblewrap user namespaces even though ``codex
        login status`` is green. Probe before claim so node health/capacity can
        degrade instead of turning a real Card into a false terminal.
        """
        lane = self._lane(cfg)
        sandbox = str(lane.get("sandbox") or "workspace-write")
        permission = {
            "read-only": ":read-only",
            "workspace-write": ":workspace",
            "danger-full-access": ":danger-full-access",
        }.get(sandbox)
        if not permission:
            return None
        command = [binary, "sandbox"]
        if lane.get("profile"):
            command.extend(["--profile", str(lane["profile"])])
        command.extend(["--permission-profile", permission])
        projects = cfg.get("projects") if isinstance(cfg, dict) else None
        if isinstance(projects, dict):
            for spec in projects.values():
                workdir = spec.get("workdir") if isinstance(spec, dict) else spec
                if workdir and os.path.isdir(os.path.expanduser(str(workdir))):
                    command.extend(["--cd", os.path.expanduser(str(workdir))])
                    break
        command.extend(["--", "/bin/true"])
        return command

    def health(self, cfg):
        if not self.configured(cfg):
            return DriverHealth(
                False,
                "%s 默认关闭；需 enabled=true + transport=process-json-v1"
                % self.descriptor.name)
        binary = self._binary(cfg)
        resolved = shutil.which(binary)
        if not resolved:
            return DriverHealth(False, "%s executable not found:%s" % (
                self.descriptor.name, binary))
        command = ([resolved, "auth", "status"] if self.vendor == "claude-code"
                   else [resolved, "login", "status"])
        try:
            checked = subprocess.run(
                command, env=self._env(cfg), stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=15, check=False)
        except (OSError, subprocess.SubprocessError) as error:
            return DriverHealth(False, "%s auth probe:%s" % (
                self.descriptor.name, type(error).__name__))
        if checked.returncode != 0:
            return DriverHealth(False, "%s CLI is not authenticated" % self.descriptor.name)
        if self.vendor == "codex":
            probe = self._codex_sandbox_probe(cfg, resolved)
            if probe:
                try:
                    checked = subprocess.run(
                        probe, env=self._env(cfg), stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                        text=True, timeout=15, check=False)
                except (OSError, subprocess.SubprocessError) as error:
                    return DriverHealth(False, "%s sandbox probe:%s" % (
                        self.descriptor.name, type(error).__name__))
                if checked.returncode != 0:
                    detail = str(checked.stderr or checked.stdout or "").strip()[:300]
                    return DriverHealth(False, "%s sandbox probe rejected:%s" % (
                        self.descriptor.name, detail or checked.returncode))
        return DriverHealth(True, detail={"transport": "process-json-v1",
                                         "binary": resolved,
                                         "sandbox_checked": self.vendor == "codex"})

    def _command(self, card, cfg, prompt, session_id=""):
        lane = self._lane(cfg)
        binary = self._binary(cfg)
        receipt = card.get("_tool_policy") if isinstance(card.get("_tool_policy"), dict) else {}
        effective = receipt.get("effective") if isinstance(receipt, dict) else {}
        effective = effective if isinstance(effective, dict) else {}
        if self.vendor == "claude-code":
            # Claude's allowed/disallowedTools options are variadic.  A prompt
            # appended after them is consumed as another tool name, leaving
            # print mode with no input.  Bind the positional prompt immediately
            # after ``-p`` before any variadic options.
            command = [binary, "-p", prompt,
                       "--output-format", "stream-json", "--verbose",
                       "--permission-mode", str(lane.get("permission_mode") or "dontAsk"),
                       "--no-chrome"]
            if lane.get("model"):
                command.extend(["--model", str(lane["model"])])
            if lane.get("use_assignee_agent") and card.get("assignee"):
                command.extend(["--agent", str(card["assignee"])])
            allowed = effective.get("allowed_tools", lane.get("allowed_tools"))
            if isinstance(allowed, list):
                command.extend(["--allowedTools", ",".join(str(item) for item in allowed)])
            disallowed = effective.get("disallowed_tools")
            if isinstance(disallowed, list) and disallowed:
                command.extend(["--disallowedTools", ",".join(str(item) for item in disallowed)])
            if session_id:
                command.extend(["--resume", session_id])
            return command

        if session_id:
            command = [binary, "exec"]
            if effective.get("sandbox"):
                # `--sandbox` is an `exec` option and must precede the
                # `resume` subcommand; this keeps cold resume under the exact
                # sandbox frozen in the durable policy receipt.
                command.extend(["--sandbox", str(effective["sandbox"])])
            command.extend(["resume", "--json"])
            if lane.get("model"):
                command.extend(["--model", str(lane["model"])])
            command.extend([session_id, prompt])
            return command
        command = [binary, "exec", "--json", "--color", "never",
                   "--cd", str(card.get("workdir") or "")]
        # Current Codex CLI makes these flags mutually exclusive.  The normal
        # Runner lane chooses an explicit sandbox; approve-for-me is a separate
        # opt-in that itself implies the workspace-write sandbox.
        policy_sandbox = effective.get("sandbox")
        if policy_sandbox:
            command.extend(["--sandbox", str(policy_sandbox)])
        elif lane.get("approve_for_me") is True:
            command.append("--approve-for-me")
        else:
            command.extend(["--sandbox", str(lane.get("sandbox") or "workspace-write")])
        if lane.get("model"):
            command.extend(["--model", str(lane["model"])])
        if lane.get("profile"):
            command.extend(["--profile", str(lane["profile"])])
        command.append(prompt)
        return command

    @staticmethod
    def _stop(process):
        if process.poll() is not None:
            return
        try:
            if os.name != "nt":
                os.killpg(process.pid, signal.SIGTERM)
            else:  # pragma: no cover - exercised by Windows deployment
                process.terminate()
            process.wait(timeout=5)
        except Exception:  # noqa: BLE001
            try:
                if os.name != "nt":
                    os.killpg(process.pid, signal.SIGKILL)
                else:  # pragma: no cover
                    process.kill()
            except Exception:  # noqa: BLE001
                pass

    def run(self, card, context, cfg, mcp):
        health = self.health(cfg)
        if not health.ready:
            raise DriverUnavailable(health.reason)

        project = card.get("project") or "(unknown)"
        log = RunLog(_cfg_get(cfg, "runlog", "dir", default="~/.oc/runlogs"),
                     project=project, board=card.get("board"), card_id=card.get("id"),
                     run_id=card.get("run_id"))
        checkpoint = card.get("_checkpoint") if isinstance(card.get("_checkpoint"), dict) else {}
        handle = checkpoint.get("external_handle") if isinstance(checkpoint, dict) else {}
        handle = dict(handle) if isinstance(handle, dict) else {}
        session_id = str(handle.get("process_session_id") or "")
        answer = checkpoint.get("pending_answer") if isinstance(checkpoint, dict) else None
        prompt = _prompt(card, context, self.descriptor.executor, recovery_answer=answer)
        command = self._command(card, cfg, prompt, session_id=session_id)
        writer = card.get("_checkpoint_fn")

        try:
            process = subprocess.Popen(
                command, cwd=card.get("workdir") or None, env=self._env(cfg),
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, bufsize=1, start_new_session=(os.name != "nt"))
        except OSError as error:
            raise DriverUnavailable("%s start:%s" % (
                self.descriptor.name, type(error).__name__)) from error

        handle.update({"process_pid": process.pid, "process_driver": self.descriptor.name})
        if card.get("_workspace"):
            handle["workspace"] = card.get("_workspace")
        if callable(writer):
            writer("running", external_handle=handle,
                   cursor=checkpoint.get("cursor") if isinstance(checkpoint, dict) else None)
        log.append("process.started", {
            "driver": self.descriptor.name, "pid": process.pid,
            "resumed": bool(session_id),
            "card": {key: card.get(key) for key in
                     ("id", "board", "run_id", "project", "execution_id", "workdir")
                     if card.get(key) is not None},
        })

        lines = queue.Queue()

        def read_stream(stream, name):
            try:
                for line in iter(stream.readline, ""):
                    lines.put((name, line.rstrip("\n")))
            finally:
                lines.put((name, None))

        for stream, name in ((process.stdout, "stdout"), (process.stderr, "stderr")):
            threading.Thread(target=read_stream, args=(stream, name), daemon=True).start()

        final_text = []
        cursor = 0
        terminal = None
        terminal_reason = ""
        closed = set()
        max_seconds = float(self._lane(cfg).get("max_run_seconds")
                            or _cfg_get(cfg, "gateway", "max_run_seconds", default=3600)
                            or 3600)
        started_at = time.time()
        try:
            while len(closed) < 2 or process.poll() is None or not lines.empty():
                cancel_event = card.get("_cancel_event")
                if cancel_event is not None and cancel_event.is_set():
                    self._stop(process)
                    if callable(writer):
                        try:
                            writer("cancelled", external_handle=handle, cursor=str(cursor))
                        except DriverUnavailable:
                            pass
                    return {"sig": "cancelled", "reason": "supervisor cancelled execution",
                            "process_session_id": session_id, "runlog": log.path}
                if time.time() - started_at > max_seconds:
                    self._stop(process)
                    return {"sig": "blocked",
                            "reason": "runner.timeout:%s exceeded %ss" % (
                                self.descriptor.name, int(max_seconds)),
                            "process_session_id": session_id, "runlog": log.path}
                try:
                    source, raw = lines.get(timeout=0.2)
                except queue.Empty:
                    continue
                if raw is None:
                    closed.add(source)
                    continue
                if source == "stderr":
                    log.append("process.stderr", {"text": raw[:4000]})
                    continue
                cursor += 1
                try:
                    event = json.loads(raw)
                except (TypeError, ValueError):
                    log.append("process.stdout", {"text": raw[:4000]})
                    continue
                log.append("event", event)
                found_session = _session_id(self.vendor, event)
                if found_session:
                    session_id = found_session
                    handle["process_session_id"] = session_id
                text = _event_text(self.vendor, event)
                if text:
                    final_text.append(text)
                current = _terminal(self.vendor, event)
                if current:
                    terminal = current
                    terminal_reason = str(event.get("result") or event.get("message") or "")[:500]
                    if current == "blocked":
                        request_id = "%s:%s" % (card.get("execution_id") or card.get("id"), cursor)
                        if callable(writer):
                            writer("waiting_human", external_handle=handle, cursor=str(cursor),
                                   pending_request_id=request_id)
                        return {
                            "sig": "blocked", "reason": terminal_reason or "CLI permission denied",
                            "hitl_request": {
                                "request_id": request_id, "kind": "input",
                                "question": (terminal_reason or
                                             "%s needs human input before it can continue"
                                             % self.descriptor.name),
                                "options": [], "tool_call": {}, "source": "process-json",
                                "resume": {"process_session_id": session_id,
                                           "driver": self.descriptor.name},
                            },
                            "process_session_id": session_id, "runlog": log.path,
                        }
                if callable(writer):
                    writer("running", external_handle=handle, cursor=str(cursor))
        finally:
            if process.poll() is None:
                self._stop(process)

        returncode = process.wait()
        # Both protocols promise a structured terminal event.  A wrapper can
        # exit 0 after receiving SIGTERM even though the underlying turn never
        # completed (observed with Codex's Node launcher).  Clean EOF without
        # ``turn.completed``/Claude ``result`` is therefore a protocol failure,
        # never evidence of successful work.
        if terminal is None and returncode != 0:
            terminal = "failed"
        text = "\n".join(item for item in final_text if item).strip()
        if terminal == "done":
            result = text.splitlines()[-1][:500] if text else "%s completed" % self.descriptor.name
            return {"sig": "done", "result": result, "summary": text[-4000:] or result,
                    "process_session_id": session_id, "runlog": log.path}
        return {"sig": "failed",
                "reason": terminal_reason or (
                    "%s protocol EOF without terminal event (exit %s)" %
                    (self.descriptor.name, returncode)),
                "process_session_id": session_id, "runlog": log.path}


__all__ = ["ProcessJsonDriver", "_event_text", "_session_id", "_terminal"]
