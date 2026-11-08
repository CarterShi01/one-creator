"""B4: worker execution evidence attested by the Hands Provider inventory.

Under the managed graph, Profile materials are served by OC itself at the
Task's pinned generation (MCP ``open``/``inspect`` on exact references), so
nothing Profile-specific is installed on a worker. What must be proven is that
the selected Agent's harness is ready on the selected, online Host. Only the
Provider (Omnigent) can attest that, and it does through its inventory:
``get_host(...).harness_readiness`` and ``list_agents()``. This source turns
that Provider evidence into ``VerifiedWorkerCapability``; it never infers
readiness from names, and any missing or non-ready fact fails closed.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterator, Mapping
from contextlib import contextmanager

from contexture.core.graph.canonical import canonical_json

from .version_admission import VerifiedWorkerCapability, WorkerSelection


def _digest(value: object) -> str:
    return "sha256:" + hashlib.sha256(canonical_json(value)).hexdigest()


class ProviderWorkerCapabilitySource:
    """``WorkerCapabilitySource`` over a Hands inventory provider."""

    def __init__(self, provider):
        self.provider = provider

    def _evidence(self, worker: WorkerSelection) -> dict:
        if worker.provider != self.provider.name:
            raise RuntimeError("unsupported: worker belongs to another Provider")
        host = self.provider.get_host(worker.host_ref)
        if (host.availability != "available" or host.online is not True
                or host.ref != worker.host_ref):
            raise RuntimeError("unsupported: selected Host is not online and available")
        agent = next((row for row in self.provider.list_agents() if row.ref == worker.agent_ref), None)
        if agent is None or agent.availability != "available" or not agent.harness:
            raise RuntimeError("unsupported: selected Agent has no attested harness")
        readiness = host.harness_readiness or {}
        if readiness.get(agent.harness) is not True:
            state = readiness.get(agent.harness, "unknown")
            raise RuntimeError(f"unsupported: harness {agent.harness} is not ready on the Host ({state})")
        capabilities = self.provider.capabilities()
        return {
            # Only the selected harness's own readiness: other harnesses changing
            # on the Host do not invalidate a frozen admission.
            "host": {"ref": host.ref, "harness": agent.harness, "ready": True,
                     "sandbox": host.sandbox_provider},
            "agent": {"ref": agent.ref, "harness": agent.harness},
            "provider": {"name": self.provider.name,
                         "upstream_version": getattr(capabilities, "upstream_version", None)},
            "observed_at": host.observed_at,
        }

    def verify(self, worker: WorkerSelection, subject: Mapping[str, object]) -> VerifiedWorkerCapability:
        evidence = self._evidence(worker)
        return VerifiedWorkerCapability(
            worker=worker, execution_digest=_digest(subject),
            capability_digest=_digest({"host": evidence["host"], "agent": evidence["agent"]}),
            artifact_digest=_digest(evidence["provider"]),
            authority_revision=_digest({"observed_at": evidence["observed_at"]})[7:23],
        )

    @contextmanager
    def hold(self, capability: VerifiedWorkerCapability) -> Iterator[None]:
        """Re-attest at entry and exit; revocation during the operation fails it."""
        def current() -> tuple[str, str]:
            evidence = self._evidence(capability.worker)
            return (_digest({"host": evidence["host"], "agent": evidence["agent"]}),
                    _digest(evidence["provider"]))
        expected = (capability.capability_digest, capability.artifact_digest)
        if current() != expected:
            raise RuntimeError("upgrade_required: installed worker capability or artifact changed")
        yield
        if current() != expected:
            raise RuntimeError("upgrade_required: worker capability was revoked during the operation")


__all__ = ["ProviderWorkerCapabilitySource"]
