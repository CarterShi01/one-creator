"""The execution provider used when no Agent runtime is configured."""

from __future__ import annotations

from datetime import datetime, timezone

from ..control.domain import (
    RuntimeAgentView,
    RuntimeCapabilities,
    RuntimeCreateIntent,
    RuntimeElicitationView,
    RuntimeHarnessView,
    RuntimeHostView,
    RuntimeProviderNotFound,
    RuntimeProviderUnavailable,
    RuntimeSessionItemView,
    RuntimeSessionQuery,
    RuntimeSessionUsageView,
    RuntimeSessionView,
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class DisabledHandsProvider:
    name = "disabled"

    def capabilities(self) -> RuntimeCapabilities:
        return RuntimeCapabilities(
            provider=self.name, availability="disabled", observed_at=_now(),
            detail="OC_HANDS_PROVIDER is disabled",
        )

    def list_hosts(self) -> list[RuntimeHostView]:
        return []

    def list_agents(self) -> list[RuntimeAgentView]:
        return []

    def get_host(self, ref: str) -> RuntimeHostView:
        raise RuntimeProviderNotFound(f"runtime provider is disabled: {ref}")

    def list_harnesses(self, host_ref: str | None = None) -> list[RuntimeHarnessView]:
        return []

    def list_sessions(self, query: RuntimeSessionQuery) -> tuple[list[RuntimeSessionView], str | None]:
        return [], None

    def get_session(self, ref: str) -> RuntimeSessionView:
        raise RuntimeProviderNotFound(f"runtime provider is disabled: {ref}")

    def set_session_archived(self, ref: str, archived: bool) -> RuntimeSessionView:
        raise RuntimeProviderUnavailable("runtime provider is disabled")

    def set_session_collaboration_mode(self, ref: str, mode: str) -> RuntimeSessionView:
        raise RuntimeProviderUnavailable("runtime provider is disabled")

    def get_session_usage(self, ref: str) -> RuntimeSessionUsageView:
        raise RuntimeProviderUnavailable("runtime provider is disabled")

    def get_session_items(self, ref: str, *, after: str | None = None,
                          limit: int = 20) -> tuple[list[RuntimeSessionItemView], str | None]:
        raise RuntimeProviderUnavailable("runtime provider is disabled")

    def get_pending_elicitations(self, ref: str) -> list[RuntimeElicitationView]:
        raise RuntimeProviderUnavailable("runtime provider is disabled")

    def send_session_message(self, ref: str, message: str, *, delivery_key: str,
                             interrupt: bool = False) -> dict:
        raise RuntimeProviderUnavailable("runtime provider is disabled")

    def resolve_elicitation(self, ref: str, elicitation_ref: str, *, action: str,
                            content: dict | None = None) -> dict:
        raise RuntimeProviderUnavailable("runtime provider is disabled")

    def interrupt_session(self, ref: str) -> dict:
        raise RuntimeProviderUnavailable("runtime provider is disabled")

    def stop_session(self, ref: str) -> dict:
        raise RuntimeProviderUnavailable("runtime provider is disabled")

    def find_session_by_intent(self, intent_digest: str) -> RuntimeSessionView | None:
        raise RuntimeProviderUnavailable("runtime provider is disabled")

    def create_session(self, intent: RuntimeCreateIntent,
                       intent_digest: str) -> RuntimeSessionView:
        raise RuntimeProviderUnavailable("runtime provider is disabled")

    def ensure_initial_message(self, session_ref: str, message: str,
                               delivery_key: str) -> bool:
        raise RuntimeProviderUnavailable("runtime provider is disabled")


__all__ = ["DisabledHandsProvider"]
