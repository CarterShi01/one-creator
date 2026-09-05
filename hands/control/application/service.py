"""Authorized Omnigent inventory and Host identity links."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone

from oc_app.platform.invocation.permissions import require_permission

from ..domain import RuntimeBindingConflict, RuntimeHostLink, RuntimeProviderError
from .ports import HandsInventoryProvider, HandsRepository


def _now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True, slots=True)
class HandsActor:
    principal_id: str
    founder: bool = False
    allowed_projects: tuple[str, ...] = ()
    permissions: frozenset[str] = frozenset()


@dataclass(slots=True)
class HandsApplication:
    """Thin control plane; Omnigent owns Agents, Hosts, Harnesses and Sessions."""

    provider: HandsInventoryProvider
    actor: Callable[[], HandsActor]
    repository: HandsRepository | None = None
    clock: Callable[[], str] = _now
    machine_exists: Callable[[str], bool] | None = None

    @staticmethod
    def _owner_ref(actor: HandsActor) -> str:
        return actor.principal_id if actor.principal_id.startswith("principal://") else (
            f"principal://{actor.principal_id}"
        )

    def _repository(self) -> HandsRepository:
        if self.repository is None:
            raise RuntimeError("runtime Host-link repository is not configured")
        return self.repository

    def _authorize_inventory(self) -> None:
        require_permission(self.actor().permissions, "runtime.infrastructure")

    def _failure(self, error: RuntimeProviderError, *, data=None) -> dict:
        return {
            "provider": self.provider.name,
            "availability": error.availability,
            "observed_at": None,
            "data": [] if data is None else data,
            "error": {"code": error.code, "message": str(error)},
        }

    def capabilities(self) -> dict:
        self._authorize_inventory()
        try:
            result = self.provider.capabilities().as_dict()
            result["ownership"] = {
                "agent": "omnigent", "host": "omnigent", "harness": "omnigent",
                "session": "omnigent", "task_binding": "oc-app",
            }
            return result
        except RuntimeProviderError as error:
            return self._failure(error, data={})

    def hosts(self) -> dict:
        self._authorize_inventory()
        try:
            values = self.provider.list_hosts()
            observed = values[0].observed_at if values else self.provider.capabilities().observed_at
            return {
                "provider": self.provider.name, "availability": "available",
                "observed_at": observed, "data": [item.as_dict() for item in values],
            }
        except RuntimeProviderError as error:
            return self._failure(error)

    def onboarding(self) -> dict:
        """Task-free readiness under OC's configured Provider credential.

        Only Omnigent can attest Host/harness readiness. OC install receipts
        stay on the machine; account credential activity is not a heartbeat.
        """
        self._authorize_inventory()
        inventory = self.hosts()
        links = self._repository().host_links(self._owner_ref(self.actor()))
        by_host = {link.provider_host_ref: link for link in links
                   if link.provider == self.provider.name}
        hosts = []
        for host in inventory["data"]:
            link = by_host.get(host["ref"])
            readiness = host.get("harness_readiness") or {}
            # A configured harness from an older Provider response does not
            # prove executable/auth readiness. Preserve it as unknown.
            names = sorted(set(readiness) | set(host.get("configured_harnesses") or ()))
            checks = []
            for name in names:
                value = readiness.get(name)
                state = ("ready" if value is True else
                         value if value in ("binary-missing", "needs-auth", "version-too-low")
                         else "unknown")
                checks.append({"harness": name, "state": state,
                               "usable": host.get("online") is True and state == "ready"})
            hosts.append({"ref": host["ref"], "name": host.get("name"),
                          "online": host.get("online"), "status": host["status"],
                          "observed_at": host["observed_at"],
                          "machine_ref": link.machine_ref if link else None,
                          "checks": checks})
        return {"schema_version": "oc.runtime-onboarding/1",
                "inventory_scope": "oc_configured_provider",
                "availability": inventory["availability"],
                "observed_at": inventory["observed_at"],
                "owner_ref": self._owner_ref(self.actor()),
                "hosts": hosts,
                **({"error": inventory["error"]} if "error" in inventory else {})}

    def agents(self) -> dict:
        self._authorize_inventory()
        try:
            values = self.provider.list_agents()
            observed = values[0].observed_at if values else self.provider.capabilities().observed_at
            return {
                "provider": self.provider.name, "availability": "available",
                "observed_at": observed, "data": [item.as_dict() for item in values],
            }
        except RuntimeProviderError as error:
            return self._failure(error)

    def host(self, ref: str) -> dict:
        self._authorize_inventory()
        try:
            return self.provider.get_host(ref).as_dict()
        except RuntimeProviderError as error:
            return self._failure(error, data={})

    def harnesses(self, host_ref: str | None = None) -> dict:
        self._authorize_inventory()
        try:
            values = self.provider.list_harnesses(host_ref)
            observed = values[0].observed_at if values else self.provider.capabilities().observed_at
            return {
                "provider": self.provider.name, "availability": "available",
                "observed_at": observed, "data": [item.as_dict() for item in values],
            }
        except RuntimeProviderError as error:
            return self._failure(error)

    def sessions(self, *, limit: int = 100, cursor: str | None = None,
                 include_archived: bool = False, kind: str = "any",
                 provider_project_ref: str | None = None) -> dict:
        from ..domain import RuntimeSessionQuery

        self._authorize_inventory()
        query = RuntimeSessionQuery(
            limit=limit, cursor=cursor, include_archived=include_archived,
            kind=kind, provider_project_ref=provider_project_ref,  # type: ignore[arg-type]
        )
        try:
            values, next_cursor = self.provider.list_sessions(query)
            observed = values[0].observed_at if values else self.provider.capabilities().observed_at
            return {
                "provider": self.provider.name, "availability": "available",
                "observed_at": observed, "data": [item.as_dict() for item in values],
                "next_cursor": next_cursor,
            }
        except RuntimeProviderError as error:
            return {**self._failure(error), "next_cursor": None}

    def session(self, ref: str) -> dict:
        self._authorize_inventory()
        try:
            return self.provider.get_session(ref).as_dict()
        except RuntimeProviderError as error:
            return self._failure(error, data={})

    def host_links(self) -> dict:
        actor = self.actor()
        require_permission(actor.permissions, "runtime.infrastructure")
        rows = self._repository().host_links(self._owner_ref(actor))
        return {"count": len(rows), "data": [row.model_dump(mode="json") for row in rows]}

    def link_host(self, provider_host_ref: str, machine_ref: str, *,
                  expected_revision: int | None = None) -> dict:
        actor = self.actor()
        require_permission(actor.permissions, "runtime.infrastructure")
        owner = self._owner_ref(actor)
        repository = self._repository()
        if self.machine_exists is not None and not self.machine_exists(machine_ref):
            raise ValueError("machine_ref is not a declared OC Machine")
        self.provider.get_host(provider_host_ref)
        existing = repository.host_link(owner, self.provider.name, provider_host_ref)
        if existing is None:
            if expected_revision is not None:
                raise RuntimeBindingConflict(
                    "runtime Host link does not exist at expected revision"
                )
            link = RuntimeHostLink(
                owner_ref=owner, provider=self.provider.name,
                provider_host_ref=provider_host_ref, machine_ref=machine_ref,
                paired_by=owner, created_at=self.clock(),
            )
            repository.put_host_link(link)
            return {"created": True, "link": link.model_dump(mode="json")}
        if existing.machine_ref == machine_ref:
            return {"created": False, "link": existing.model_dump(mode="json")}
        if expected_revision != existing.revision:
            raise RuntimeBindingConflict(
                "repairing a Host link requires its expected revision"
            )
        repaired = existing.model_copy(update={
            "machine_ref": machine_ref, "paired_by": owner,
            "revision": existing.revision + 1,
        })
        repository.update_host_link(repaired, expected_revision=existing.revision)
        return {
            "created": False, "repaired": True,
            "link": repaired.model_dump(mode="json"),
        }


__all__ = ["HandsActor", "HandsApplication"]
