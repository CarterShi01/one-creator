"""Narrow Prefect control used by explicit takeover/return operations."""

from __future__ import annotations

import time
from uuid import UUID

from prefect.client.orchestration import get_client
from prefect.states import Cancelled


class PrefectAttemptControl:
    def __init__(self, *, suspend_timeout_seconds: float = 30.0,
                 poll_interval_seconds: float = 0.25) -> None:
        self.suspend_timeout_seconds = max(0.0, float(suspend_timeout_seconds))
        self.poll_interval_seconds = max(0.01, float(poll_interval_seconds))

    def suspend(self, flow_run_ref: str, attempt_id: str) -> None:
        """Wait until the owning Flow has cooperatively suspended itself."""

        deadline = time.monotonic() + self.suspend_timeout_seconds
        with get_client(sync_client=True) as client:
            while True:
                run = client.read_flow_run(UUID(str(flow_run_ref)))
                raw_type = getattr(getattr(run, "state", None), "type", "")
                state_type = str(getattr(raw_type, "value", raw_type)).upper()
                if state_type == "PAUSED":
                    return
                if state_type in {"COMPLETED", "FAILED", "CRASHED", "CANCELLED"}:
                    raise RuntimeError(
                        f"Prefect Flow became {state_type} before takeover suspension"
                    )
                if time.monotonic() >= deadline:
                    raise RuntimeError(
                        f"Prefect did not acknowledge takeover suspension for {attempt_id}"
                    )
                time.sleep(self.poll_interval_seconds)

    def resume(self, flow_run_ref: str) -> None:
        with get_client(sync_client=True) as client:
            result = client.resume_flow_run(UUID(str(flow_run_ref)))
        status = getattr(result, "status", "")
        if str(getattr(status, "value", status)).upper() not in {"ACCEPT", "ACCEPTED"}:
            raise RuntimeError("Prefect did not accept control return")

    def cancel(self, flow_run_ref: str, attempt_id: str) -> None:
        """Terminally stop an explicitly human-terminated automatic attempt."""
        with get_client(sync_client=True) as client:
            result = client.set_flow_run_state(
                UUID(str(flow_run_ref)),
                Cancelled(message=f"Stopped by OC operator for {attempt_id}"), force=True,
            )
        status = getattr(result, "status", "")
        if str(getattr(status, "value", status)).upper() not in {"ACCEPT", "ACCEPTED"}:
            raise RuntimeError("Prefect did not accept execution stop")


__all__ = ["PrefectAttemptControl"]
