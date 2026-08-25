"""Stable AgentRun errors independent of the Hermes transport."""


class AgentRunError(RuntimeError):
    code = "agent-run-error"


class AgentRunInvalid(ValueError):
    code = "gateway-invalid"


class AgentRunProviderError(AgentRunError):
    code = "gateway-error"


class AgentRunUnreachable(AgentRunProviderError):
    code = "gateway-unreachable"


class ScheduledRunNotFound(AgentRunError):
    code = "cron-not-found"


class ScheduledRunAlreadyRunning(AgentRunError):
    code = "cron-already-running"


__all__ = [
    "AgentRunError", "AgentRunInvalid", "AgentRunProviderError", "AgentRunUnreachable",
    "ScheduledRunAlreadyRunning", "ScheduledRunNotFound",
]
