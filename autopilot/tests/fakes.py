"""In-memory stand-ins for OC's lease contract and for the local engine."""

from __future__ import annotations

import itertools

from oc_autopilot.engine.base import GONE, IDLE, RUNNING, EngineError, SessionState
from oc_autopilot.oc import OCError


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class FakeLeases:
    """One OC with a queue of Tasks; leases keyed by token."""

    def __init__(self) -> None:
        self.queue: list[dict] = []
        self.leases: dict[str, dict] = {}
        self.calls: list[tuple] = []
        self.created: list[dict] = []
        self.unreachable = False
        self._ids = itertools.count(1)

    def add_task(self, project: str = "demo", title: str = "Fix the bug") -> dict:
        number = next(self._ids)
        task = {"id": str(number), "ref": f"kanban://{project}/_work/{number}",
                "project": project, "title": title, "description": "Make the tests pass."}
        self.queue.append(task)
        return task

    def client(self, agent: str, machine: str = "machine://box") -> "FakeLeaseClient":
        return FakeLeaseClient(self, agent, machine)

    def lease(self, token: str) -> dict:
        return self.leases[token]


class FakeLeaseClient:
    def __init__(self, oc: FakeLeases, agent: str, machine: str) -> None:
        self.oc, self.agent, self.machine = oc, agent, machine

    def _guard(self) -> None:
        if self.oc.unreachable:
            raise OCError("unreachable", reachable=False)

    def register(self, **values) -> dict:
        self._guard()
        self.oc.calls.append(("register", self.agent, values))
        return {"ok": True}

    def next_task(self, slot: int) -> dict:
        self._guard()
        self.oc.calls.append(("next", self.agent, slot))
        if not self.oc.queue:
            return {"ok": True, "work": None, "reason": "none"}
        task = self.oc.queue.pop(0)
        token = f"tok-{task['id']}"
        self.oc.leases[token] = {
            "state": "active", "task": task, "slot": slot, "agent": self.agent,
            "control": {"desired": "continue", "note": "", "pause_reason": "", "revision": 0},
            "answer_pending": False, "released": None, "reports": [],
        }
        return {"ok": True, "work": {
            "lease": {"lease_id": f"wl_{task['id']}", "token": token, "attempt_no": 1,
                      "report_every_seconds": 300},
            "task": task, "execution": {"execution_ref": "work/task-execution"},
            "instructions": "Hold the Task.", "control": dict(self.oc.leases[token]["control"]),
        }}

    def check(self, token: str) -> dict:
        self._guard()
        lease = self.oc.leases[token]
        self.oc.calls.append(("check", token))
        if lease["state"] not in {"active", "waiting_human"}:
            return {"ok": False, "ended": True, "state": lease["state"]}
        return {"ok": True, "state": lease["state"], "control": dict(lease["control"]),
                "answer_pending": lease["answer_pending"]}

    def report(self, token: str, summary: str) -> dict:
        self._guard()
        self.oc.leases[token]["reports"].append(summary)
        self.oc.leases[token]["answer_pending"] = False
        return {"ok": True}

    def release(self, token: str, reason: str, *, blocked: bool = False) -> dict:
        self._guard()
        lease = self.oc.leases[token]
        lease["state"], lease["released"] = "released", {"reason": reason, "blocked": blocked}
        return {"ok": True}

    def create_task(self, arguments: dict) -> dict:
        self._guard()
        self.oc.created.append(arguments)
        task = self.oc.add_task(arguments["project"], arguments["title"])
        return {"ok": True, "task": task}


class FakeEngine:
    """Sessions whose state the test sets; records every message."""

    def __init__(self) -> None:
        self.sessions: dict[str, dict] = {}
        self.opened: list[tuple] = []
        self.stopped: list[str] = []
        self.ready_failures = 0
        self.fail_open = False
        self.ready = {"claude": "ready", "codex": "ready"}
        self._ids = itertools.count(1)

    def ensure_ready(self) -> None:
        if self.ready_failures:
            self.ready_failures -= 1
            raise EngineError("not running")

    def open(self, spec) -> str:
        if self.fail_open:
            raise EngineError("cannot open")
        ref = f"s{next(self._ids)}"
        self.sessions[ref] = {"status": RUNNING, "activity": 0, "messages": [spec.first_message],
                              "spec": spec}
        self.opened.append((ref, spec))
        return ref

    def send(self, ref: str, text: str) -> None:
        session = self.sessions[ref]
        session["messages"].append(text)
        session["status"], session["activity"] = RUNNING, session["activity"] + 1

    def stop(self, ref: str) -> None:
        self.stopped.append(ref)
        if ref in self.sessions:
            self.sessions[ref]["status"] = GONE

    def state(self, ref: str) -> SessionState:
        session = self.sessions.get(ref)
        if session is None:
            return SessionState(GONE)
        return SessionState(session["status"], activity=str(session["activity"]))

    def find(self, labels):
        return None

    def agents(self) -> dict:
        return dict(self.ready)

    def describe(self) -> dict:
        return {"engine": "fake"}

    # test helpers
    def finish_turn(self, ref: str) -> None:
        self.sessions[ref]["status"] = IDLE
        self.sessions[ref]["activity"] += 1

    def work(self, ref: str) -> None:
        self.sessions[ref]["activity"] += 1
