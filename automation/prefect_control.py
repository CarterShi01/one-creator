"""Narrow Prefect control used by explicit takeover/return operations."""

from __future__ import annotations

from uuid import UUID

from prefect.client.orchestration import get_client
from prefect.states import Cancelled, Paused


class PrefectAttemptControl:
    def suspend(self, flow_run_ref: str, attempt_id: str) -> None:
        with get_client(sync_client=True) as client:
            result = client.set_flow_run_state(
                UUID(str(flow_run_ref)),
                Paused(reschedule=False, pause_key=f"oc-takeover-{attempt_id}"),
                force=True,
            )
        status = getattr(result, "status", "")
        if str(getattr(status, "value", status)).upper() not in {"ACCEPT", "ACCEPTED"}:
            raise RuntimeError("Prefect did not accept takeover suspension")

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
