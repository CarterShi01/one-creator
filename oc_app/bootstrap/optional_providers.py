"""Provider-neutral unavailable adapters for the Personal composition.

Personal keeps the product's durable authorities and MCP surface online while
optional automation and resident-Agent depth is absent. These adapters are
deliberately dependency-free: selecting Personal must not import an Agent or
orchestrator SDK merely to report that it is not installed.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime


class OptionalProviderUnavailable(RuntimeError):
    code = "optional-provider-unavailable"


def _now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


class UnavailableScheduleProvider:
    def _unavailable(self, *_args: object, **_kwargs: object):
        raise OptionalProviderUnavailable("scheduling is not enabled on this Instance")

    list_jobs = detail = runs = run_output = create = update = delete = _unavailable
    pause = resume = run_now = status = _unavailable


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
    "UnavailableScheduleProvider",
    "unavailable_runtime_probe",
]
