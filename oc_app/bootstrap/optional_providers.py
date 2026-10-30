"""Provider-neutral unavailable adapters for the Personal composition.

Personal keeps the product's durable authorities and MCP surface online while
optional automation and resident-Agent depth is absent. These adapters are
deliberately dependency-free: selecting Personal must not import an Agent or
orchestrator SDK merely to report that it is not installed.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from datetime import UTC, datetime


class OptionalProviderUnavailable(RuntimeError):
    code = "optional-provider-unavailable"


def _now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


class UnavailableTeamCollaborator:
    def descriptor(self) -> dict:
        return {
            "name": "external-team-collaborator",
            "status": "unavailable",
            "detail": "Connect an external Agent after this Instance is ready.",
            "engine": "external",
            "resident": False,
        }

    def availability(self) -> str:
        return "unavailable"

    def identity(self) -> dict:
        raise OptionalProviderUnavailable("external Team collaborator is not connected")

    def session(self, _task_id: str) -> None:
        return None

    def start_turn(self, **_command: object) -> dict:
        raise OptionalProviderUnavailable("external Team collaborator is not connected")

    def run(self, _run_id: str) -> dict:
        raise OptionalProviderUnavailable("external Team collaborator is not connected")

    def stop(self, _run_id: str) -> dict:
        raise OptionalProviderUnavailable("external Team collaborator is not connected")

    def hub(self, _command: dict) -> dict:
        raise OptionalProviderUnavailable("optional skill hub is not connected")

    def create_learning_schedule(self, **_command: object) -> dict:
        raise OptionalProviderUnavailable("Team learning automation is not enabled")

    def learning_schedule(self, _job_id: str) -> dict:
        raise OptionalProviderUnavailable("Team learning automation is not enabled")

    def control_learning_schedule(self, _job_id: str, _action: str) -> dict:
        raise OptionalProviderUnavailable("Team learning automation is not enabled")


class UnavailableScheduleProvider:
    def _unavailable(self, *_args: object, **_kwargs: object):
        raise OptionalProviderUnavailable("scheduling is not enabled on this Instance")

    list_jobs = detail = runs = run_output = create = update = delete = _unavailable
    pause = resume = run_now = status = _unavailable


class UnavailableAssistantProvider:
    def capabilities(self) -> dict:
        return {
            "availability": "unavailable",
            "reason": "Connect an external Agent from System after the Instance is ready.",
            "features": {},
        }

    def _unavailable(self, *_args: object, **_kwargs: object):
        raise OptionalProviderUnavailable("resident assistant is not enabled")

    list_sessions = get_session = start_turn = get_run = stop = approve = _unavailable
    clarify = message = _unavailable

    def events(self, _run_id: str, *, cursor: str | None = None) -> Iterable[dict]:
        del cursor
        raise OptionalProviderUnavailable("resident assistant is not enabled")


def unavailable_runtime_probe(
    clock: Callable[[], str] = _now,
) -> Callable[[], dict]:
    def probe() -> dict:
        return {
            "availability": "unavailable",
            "observed_at": clock(),
            "deployments": [],
            "last_scan": None,
            "error": {
                "code": "automation-not-enabled",
                "message": "Automation depth is optional on a Personal Instance.",
            },
        }

    return probe


__all__ = [
    "OptionalProviderUnavailable",
    "UnavailableAssistantProvider",
    "UnavailableScheduleProvider",
    "UnavailableTeamCollaborator",
    "unavailable_runtime_probe",
]
