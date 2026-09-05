"""Persistent admission and confirmed-usage ledger for resource Hermes."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import threading


class ExecutionBudget:
    """Share bounded execution capacity between interactive runs and cron.

    Token totals are updated only from usage returned by Hermes.  Background
    cron that cannot report usage is counted as a start but is never presented
    as measured token consumption.
    """

    def __init__(self, path: Path, *, max_active: int, interactive_reserve: int,
                 daily_starts: int, daily_tokens: int, clock=None) -> None:
        self.path = Path(path)
        self.max_active = max(1, int(max_active))
        self.interactive_reserve = max(0, min(int(interactive_reserve), self.max_active))
        self.daily_starts = max(1, int(daily_starts))
        self.daily_tokens = max(1, int(daily_tokens))
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self._lock = threading.RLock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            state = self._load()
            now = self.clock()
            self._roll_day(state, now)
            for ref, row in list(state["active"].items()):
                state["recent"].append({**row, "ref": ref, "status": "interrupted",
                                        "ended_at": now.isoformat()})
            state["active"] = {}
            state["recent"] = state["recent"][-100:]
            self._save(state)

    def admit(self, ref: str, workload: str) -> tuple[bool, str]:
        workload = "background" if workload == "background" else "interactive"
        with self._lock:
            state = self._load()
            now = self.clock()
            self._roll_day(state, now)
            if ref in state["active"]:
                return True, "already-admitted"
            if len(state["active"]) >= self.max_active:
                return False, "active-capacity"
            if workload == "background" and len(state["active"]) >= (
                    self.max_active - self.interactive_reserve):
                return False, "interactive-capacity-reserved"
            if sum(state["starts"].values()) >= self.daily_starts:
                return False, "daily-start-limit"
            if state["confirmed_tokens"] >= self.daily_tokens:
                return False, "daily-confirmed-token-limit"
            state["starts"][workload] += 1
            state["active"][ref] = {"workload": workload,
                                    "started_at": now.isoformat()}
            self._save(state)
            return True, "admitted"

    def rebind(self, old_ref: str, new_ref: str) -> None:
        with self._lock:
            state = self._load()
            if old_ref in state["active"]:
                state["active"][new_ref] = state["active"].pop(old_ref)
                self._save(state)

    def complete(self, ref: str, status: str, usage: dict | None = None,
                 **detail: object) -> None:
        with self._lock:
            state = self._load()
            row = state["active"].pop(ref, None)
            if row is None:
                return
            measured = usage if isinstance(usage, dict) else {}
            total = max(0, int(measured.get("total_tokens") or 0))
            state["confirmed_tokens"] += total
            state["recent"].append({**row, "ref": ref, "status": str(status),
                "ended_at": self.clock().isoformat(),
                "usage_confirmed": bool(measured),
                "usage": {"input_tokens": max(0, int(measured.get("input_tokens") or 0)),
                          "output_tokens": max(0, int(measured.get("output_tokens") or 0)),
                          "total_tokens": total}, **detail})
            state["recent"] = state["recent"][-100:]
            self._save(state)

    def snapshot(self) -> dict:
        with self._lock:
            state = self._load()
            self._roll_day(state, self.clock())
            return {"day": state["day"], "active": len(state["active"]),
                    "max_active": self.max_active,
                    "interactive_reserve": self.interactive_reserve,
                    "starts": dict(state["starts"]),
                    "daily_start_limit": self.daily_starts,
                    "confirmed_tokens": state["confirmed_tokens"],
                    "daily_confirmed_token_limit": self.daily_tokens,
                    "recent": list(state["recent"][-20:])}

    def _load(self) -> dict:
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            value = {}
        if not isinstance(value, dict):
            value = {}
        value.setdefault("schema", "oc.resource-agent-budget/1")
        value.setdefault("day", "")
        value.setdefault("starts", {"interactive": 0, "background": 0})
        value["starts"].setdefault("interactive", 0)
        value["starts"].setdefault("background", 0)
        value.setdefault("confirmed_tokens", 0)
        value.setdefault("active", {})
        value.setdefault("recent", [])
        return value

    def _roll_day(self, state: dict, now: datetime) -> None:
        day = now.astimezone(timezone.utc).date().isoformat()
        if state["day"] != day:
            state.update(day=day, starts={"interactive": 0, "background": 0},
                         confirmed_tokens=0)

    def _save(self, state: dict) -> None:
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(state, ensure_ascii=False,
                                        separators=(",", ":")), encoding="utf-8")
        temporary.replace(self.path)


__all__ = ["ExecutionBudget"]
