"""B4: managed workers are admitted on Provider-attested harness readiness."""

import unittest
from dataclasses import replace
from types import SimpleNamespace

from hands.control.domain.model import RuntimeAgentView, RuntimeHostView
from hands.task_sessions.provider_capabilities import ProviderWorkerCapabilitySource
from hands.task_sessions.version_admission import WorkerSelection, admitted_execution
from typing import cast

from hands.task_sessions.application import (
    SessionProvider, TaskSessionActor, TaskSessionApplication, TaskSessionRepository, WorkAPI,
)
from oc_app.tests.check_task_sessions import Provider as SessionFixture
from oc_app.tests.check_task_sessions import Repository
from oc_app.tests.test_worker_graph_admission import ManagedWork


class Provider:
    name = "omnigent"

    def __init__(self):
        self.host = RuntimeHostView(provider="omnigent", ref="host-1", name="laptop", status="online", online=True,
                                    sandbox_provider=None, configured_harnesses=("codex",),
                                    observed_at="2026-11-08T00:00:00Z", harness_readiness={"codex": True})
        self.agents = [RuntimeAgentView(provider="omnigent", ref="agent-1", name="dev", harness="codex",
                                        observed_at="2026-11-08T00:00:00Z")]

    def get_host(self, ref):
        if ref != self.host.ref:
            raise RuntimeError("unknown host")
        return self.host

    def list_agents(self):
        return list(self.agents)

    def capabilities(self):
        return SimpleNamespace(upstream_version="1.0.0")


WORKER = WorkerSelection("omnigent", "agent-1", "host-1")


def execution():
    return ManagedWork().task_execution("demo", "2")


class InventorySessions(SessionFixture):
    """Session fixture that also exposes the Provider inventory facts."""

    def __init__(self):
        super().__init__()
        self.inventory = Provider()

    def get_host(self, ref):
        return self.inventory.get_host(ref)

    def list_agents(self):
        return self.inventory.list_agents()

    def capabilities(self):
        return self.inventory.capabilities()


class ProviderCapabilityTests(unittest.TestCase):
    def test_ready_harness_admits_the_exact_managed_execution(self):
        provider = Provider()
        source = ProviderWorkerCapabilitySource(provider)
        descriptor = execution()
        with admitted_execution(descriptor, source=source, worker=WORKER) as capability:
            self.assertEqual(capability.worker, WORKER)
        # Another harness changing on the Host does not change this evidence.
        provider.host = replace(provider.host, harness_readiness={"codex": True, "claude-code": "needs-auth"})
        again = source.verify(WORKER, {"x": 1})
        self.assertEqual(again.capability_digest, capability.capability_digest)

    def test_task_session_start_is_admitted_by_provider_evidence(self):
        work, sessions, rows = ManagedWork(), InventorySessions(), Repository()
        actor = TaskSessionActor("alice", allowed_projects=("demo",),
                                 permissions=frozenset({"runtime.workbench"}))
        app = TaskSessionApplication(
            cast(WorkAPI, work), cast(SessionProvider, sessions), cast(TaskSessionRepository, rows),
            actor=lambda: actor, clock=lambda: "2026-11-08T00:00:00Z",
            execution_support=ProviderWorkerCapabilitySource(sessions), session_owner=lambda _a, _s: True,
        )
        started = app.start("demo", "2", "start", provider_agent_ref="agent-1", provider_host_ref="host-1",
                            workspace="/workspace", origin="automation")
        self.assertTrue(started)
        sessions.inventory.host = replace(sessions.inventory.host, harness_readiness={"codex": "needs-auth"})
        with self.assertRaisesRegex(RuntimeError, "not ready"):
            app.start("demo", "2", "start-2", provider_agent_ref="agent-1", provider_host_ref="host-1",
                      workspace="/workspace", origin="automation")

    def test_missing_or_non_ready_facts_fail_closed(self):
        source_provider = Provider()
        source = ProviderWorkerCapabilitySource(source_provider)
        for change, message in (
            (lambda p: setattr(p, "host", replace(p.host, online=False)), "online"),
            (lambda p: setattr(p, "host", replace(p.host, harness_readiness={"codex": "needs-auth"})), "not ready"),
            (lambda p: setattr(p, "agents", []), "harness"),
        ):
            provider = Provider()
            change(provider)
            with self.assertRaisesRegex(RuntimeError, message):
                ProviderWorkerCapabilitySource(provider).verify(WORKER, {})
        with self.assertRaisesRegex(RuntimeError, "another Provider"):
            source.verify(WorkerSelection("other", "agent-1", "host-1"), {})

    def test_revocation_during_the_operation_is_detected(self):
        provider = Provider()
        source = ProviderWorkerCapabilitySource(provider)
        capability = source.verify(WORKER, {"subject": 1})
        with self.assertRaisesRegex(RuntimeError, "revoked|not ready"):
            with source.hold(capability):
                provider.host = replace(provider.host, harness_readiness={"codex": "binary-missing"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
