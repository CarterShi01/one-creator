"""Provider-backed Activity read projection for explicitly linked Agent Hosts.

This adapter never writes Activity.  A ``RuntimeHostLink`` partitions truth:
linked machines are projected only from the Runtime provider, while unlinked
machines remain eligible for the legacy Activity probe during migration.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
import hashlib
import re

from oc_app.modules.runtime_session.api import RuntimeProviderFailure

from ..domain import AgentNode, MachineActivity


_TERMINAL = {"archived", "deleted", "completed", "failed", "stopped"}


@dataclass(frozen=True, slots=True)
class _SessionQuery:
    """Structural input for the injected Runtime inventory port."""

    limit: int
    cursor: str | None = None


def _executor(value: str | None) -> str:
    text = str(value or "").strip().lower()
    if "claude" in text:
        return "claude-code"
    if "codex" in text:
        return "codex"
    if "hermes" in text:
        return "hermes"
    return re.sub(r"[^a-z0-9._-]+", "-", text).strip("-")[:80] or "unknown"


def _node_id(host_ref: str, harness: str) -> str:
    digest = hashlib.sha256(f"{host_ref}\0{harness}".encode()).hexdigest()[:20]
    return f"omnigent:{digest}:{_executor(harness)}"


@dataclass(frozen=True, slots=True)
class RuntimeActivitySnapshot:
    nodes: tuple[AgentNode, ...]
    legacy_machines: tuple[MachineActivity, ...]
    linked_machine_refs: tuple[str, ...]
    node_sources: dict[str, dict]
    sessions: tuple[dict, ...]
    availability: str
    observed_at: str | None
    detail: str | None = None


class RuntimeActivityProjection:
    """Join sanitized Runtime inventory with OC-owned links and bindings."""

    def __init__(self, provider, repository, *, owner_ref: Callable[[], str],
                 clock: Callable[[], str]) -> None:
        self.provider = provider
        self.repository = repository
        self.owner_ref = owner_ref
        self.clock = clock

    def linked_machine_refs(self) -> set[str]:
        owner = self.owner_ref()
        owner = owner if owner.startswith("principal://") else f"principal://{owner}"
        return {row.machine_ref for row in self.repository.host_links(owner)}

    def snapshot(self, legacy_nodes: list[AgentNode],
                 legacy_machines: list[MachineActivity]) -> RuntimeActivitySnapshot:
        owner = self.owner_ref()
        owner = owner if owner.startswith("principal://") else f"principal://{owner}"
        links = self.repository.host_links(owner)
        by_host = {row.provider_host_ref: row for row in links}
        linked_machines = {row.machine_ref for row in links}
        retained_nodes = [row for row in legacy_nodes if row.machine_ref not in linked_machines]
        retained_machines = [
            row for row in legacy_machines if row.machine_ref not in linked_machines
        ]
        legacy_sources = {
            row.node_id: {
                "source": "legacy-probe", "availability": "available",
                "observed_at": row.last_seen,
            }
            for row in retained_nodes
        }
        if not links:
            return RuntimeActivitySnapshot(
                tuple(retained_nodes), tuple(retained_machines), (), legacy_sources, (),
                "available", self.clock(),
            )

        try:
            capabilities = self.provider.capabilities()
            hosts = {row.ref: row for row in self.provider.list_hosts() if row.ref in by_host}
            harnesses = list(self.provider.list_harnesses())
            sessions, cursor = self.provider.list_sessions(_SessionQuery(limit=200))
            # Bounded inventory only.  Four pages is enough for migration
            # projection; larger fleets require an upstream filtered query.
            pages = 1
            while cursor and pages < 4:
                page, cursor = self.provider.list_sessions(
                    _SessionQuery(limit=200, cursor=cursor)
                )
                sessions.extend(page)
                pages += 1
            observed_at = capabilities.observed_at
            availability = capabilities.availability
            detail = None
            if cursor:
                # Active counts feed admission control.  A bounded prefix is
                # useful for display, but can never be called complete truth:
                # doing so could undercount busy Sessions and oversubscribe a
                # linked Host.  Keep the prefix, mark all linked nodes unknown,
                # and require a filtered upstream inventory before scheduling.
                availability = "unknown"
                detail = (
                    "Runtime Session inventory exceeded the four-page projection bound; "
                    "linked capacity is fail-closed"
                )
        except RuntimeError as error:
            if not isinstance(error, RuntimeProviderFailure):
                raise
            return self._unknown(
                retained_nodes, retained_machines, legacy_sources, links,
                availability=error.availability,
                detail=str(error),
            )

        bindings = self.repository.bindings(owner, include_released=False, limit=500)
        binding_by_session = {
            row.provider_session_ref: row
            for row in bindings if row.relationship in {"requested", "bound", "gone"}
        }
        linked_sessions = [row for row in sessions if row.host_ref in by_host]
        descriptor_by_ref = {row.ref: row for row in harnesses}
        descriptor_by_label = {str(row.label or ""): row for row in harnesses if row.label}
        harness_ref_by_alias = {
            alias: descriptor.ref
            for descriptor in harnesses
            for alias in (descriptor.ref, str(descriptor.label or ""))
            if alias
        }
        nodes, sources = list(retained_nodes), dict(legacy_sources)
        session_rows: list[dict] = []

        for session in linked_sessions:
            binding = binding_by_session.get(session.ref)
            link = by_host[str(session.host_ref)]
            session_executor = _executor(session.harness or session.agent_name)
            session_rows.append({
                "provider_session_ref": session.ref,
                "status": session.status,
                "executor_kind": session_executor,
                "machine_ref": link.machine_ref,
                "node_id": _node_id(str(session.host_ref), session.harness or session.agent_name or "unknown"),
                "project_ref": binding.project_ref if binding else None,
                "workitem_ref": binding.workitem_ref if binding else None,
                "card_ref": binding.card_ref if binding else None,
                "role_ref": binding.role_ref if binding else None,
                "binding_id": binding.binding_id if binding else None,
                "managed": binding is not None,
                "archived": session.archived,
                "observed_at": session.observed_at,
                "source": "omnigent",
            })

        active = Counter(
            (str(row.host_ref), harness_ref_by_alias.get(
                str(row.harness or row.agent_name or "unknown"),
                str(row.harness or row.agent_name or "unknown"),
            ))
            for row in linked_sessions
            if not row.archived and str(row.status).lower() not in _TERMINAL
        )
        projects: dict[tuple[str, str], set[str]] = {}
        for session in linked_sessions:
            binding = binding_by_session.get(session.ref)
            if binding and binding.project_ref:
                session_harness_ref = harness_ref_by_alias.get(
                    str(session.harness or session.agent_name or "unknown"),
                    str(session.harness or session.agent_name or "unknown"),
                )
                projects.setdefault(
                    (str(session.host_ref), session_harness_ref), set()
                ).add(binding.project_ref.removeprefix("project://"))

        for host_ref, link in by_host.items():
            host = hosts.get(host_ref)
            if host is None:
                node = self._unknown_node(link.machine_ref, host_ref, observed_at)
                nodes.append(node)
                sources[node.node_id] = {
                    "source": "omnigent", "availability": availability,
                    "observed_at": observed_at, "provider_host_ref": host_ref,
                    "detail": "linked Host is absent from Provider inventory",
                }
                continue
            configured = list(host.configured_harnesses)
            if not configured:
                configured = ["unknown"]
            for configured_ref in configured:
                descriptor = descriptor_by_ref.get(configured_ref) or descriptor_by_label.get(configured_ref)
                label = str((descriptor.label if descriptor else None) or configured_ref)
                canonical_harness_ref = descriptor.ref if descriptor else configured_ref
                executor = _executor(label)
                count = active[(host_ref, canonical_harness_ref)]
                online = host.online is True
                node = AgentNode(
                    node_id=_node_id(host_ref, label), kind="runner", driver="omnigent",
                    executor=executor, hand_ref=None, machine_ref=link.machine_ref,
                    projects=sorted(projects.get((host_ref, canonical_harness_ref), set())),
                    capacity=1, active=min(count, 64),
                    health="ok" if online else "unknown", renew_errors=0,
                    last_error="" if online else "Runtime Host is not online",
                    last_seen=host.observed_at, updated_at=host.observed_at,
                )
                nodes.append(node)
                sources[node.node_id] = {
                    "source": "omnigent",
                    "availability": (
                        availability if availability != "available" else host.availability
                    ),
                    "observed_at": host.observed_at, "provider_host_ref": host_ref,
                    "harness_ref": configured_ref,
                    # Omnigent exposes configured Harnesses but no numeric
                    # capacity. One is a conservative admission ceiling.
                    "capacity_basis": "conservative-single-seat",
                }
        return RuntimeActivitySnapshot(
            tuple(nodes), tuple(retained_machines), tuple(sorted(linked_machines)),
            sources, tuple(session_rows), availability, observed_at, detail,
        )

    def _unknown(self, retained_nodes, retained_machines, sources, links, *,
                 availability: str, detail: str) -> RuntimeActivitySnapshot:
        observed_at = self.clock()
        nodes = list(retained_nodes)
        linked = []
        for link in links:
            linked.append(link.machine_ref)
            node = self._unknown_node(link.machine_ref, link.provider_host_ref, observed_at)
            nodes.append(node)
            sources[node.node_id] = {
                "source": "omnigent", "availability": availability,
                "observed_at": None, "provider_host_ref": link.provider_host_ref,
                "detail": detail[:500],
            }
        return RuntimeActivitySnapshot(
            tuple(nodes), tuple(retained_machines), tuple(sorted(linked)), sources, (),
            availability, None, detail[:500],
        )

    @staticmethod
    def _unknown_node(machine_ref: str, host_ref: str, at: str) -> AgentNode:
        return AgentNode(
            node_id=_node_id(host_ref, "unknown"), kind="runner", driver="omnigent",
            executor="unknown", hand_ref=None, machine_ref=machine_ref, projects=[],
            capacity=0, active=0, health="unknown",
            last_error="Runtime inventory unavailable", last_seen=at, updated_at=at,
        )

    @staticmethod
    def shadow_diff(legacy_nodes: list[AgentNode], snapshot: RuntimeActivitySnapshot) -> dict:
        linked = set(snapshot.linked_machine_refs)
        legacy = {
            (str(row.machine_ref or ""), row.executor)
            for row in legacy_nodes if row.machine_ref in linked
        }
        runtime = {
            (str(row.machine_ref or ""), row.executor)
            for row in snapshot.nodes
            if snapshot.node_sources.get(row.node_id, {}).get("source") == "omnigent"
        }
        missing_runtime = sorted(legacy - runtime)
        missing_legacy = sorted(runtime - legacy)
        return {
            "source": "shadow", "availability": snapshot.availability,
            "observed_at": snapshot.observed_at,
            "linked_machine_refs": sorted(linked),
            "legacy_only": [
                {"machine_ref": machine, "executor_kind": executor}
                for machine, executor in missing_runtime
            ],
            "runtime_only": [
                {"machine_ref": machine, "executor_kind": executor}
                for machine, executor in missing_legacy
            ],
            "matches": len(legacy & runtime),
        }


__all__ = ["RuntimeActivityProjection", "RuntimeActivitySnapshot"]
