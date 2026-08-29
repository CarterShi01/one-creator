"""Managed Session binding and Runtime Host link persistence invariants."""

from __future__ import annotations

import json
import sqlite3
import tempfile
from pathlib import Path

from oc_app.modules.runtime_session.adapters import (
    ObjectDbRuntimeRepository, OmnigentRuntimeProvider,
)
from oc_app.modules.runtime_session.adapters.agent_spec import compile_managed_agent_spec
from oc_app.modules.runtime_session.application import RuntimeActor, RuntimeApplication
from oc_app.modules.runtime_session.domain import RuntimeBindingConflict
from oc_app.modules.runtime_session.domain import (
    ManagedSessionBinding, RuntimeCreatedSession, RuntimeHostView,
    RuntimeProviderNotFound, RuntimeProviderUnavailable,
    RuntimeSessionIntent, RuntimeSessionView,
)

NOW = "2026-08-29T13:00:00Z"


class TimeoutAfterCommitProvider:
    name = "omnigent"

    def __init__(self) -> None:
        self.creates = 0
        self.by_intent: dict[str, RuntimeSessionView] = {}
        self.controls: list[str] = []

    def find_session_by_intent(self, intent_digest: str):
        return self.by_intent.get(intent_digest)

    def create_session(self, intent, intent_digest: str):
        self.creates += 1
        session = RuntimeSessionView(
            provider="omnigent", ref="conv_after_timeout", title=intent.title,
            status="idle", agent_ref=intent.provider_agent_ref, agent_name="Codex",
            harness=intent.executor_kind, host_ref=intent.provider_host_ref, runner_ref=None,
            runner_online=None, host_online=True, archived=False, parent_ref=None,
            root_ref="conv_after_timeout", provider_project_ref=None,
            pending_elicitations=0, created_at=1, updated_at=1, observed_at=NOW,
        )
        self.by_intent[intent_digest] = session
        raise RuntimeProviderUnavailable("response was lost after upstream commit")

    def update_session(self, ref, changes):
        self.controls.append("update")
        return next(iter(self.by_intent.values()))

    def interrupt_session(self, ref):
        self.controls.append("interrupt")
        return {"queued": True, "denied": False}

    def archive_session(self, ref):
        self.controls.append("archive")
        return next(iter(self.by_intent.values()))

    def delete_session(self, ref):
        self.controls.append("delete")
        return {"deleted": True, "provider_ref": ref}


class OutcomeUnknownWithoutCommitProvider(TimeoutAfterCommitProvider):
    """Simulate a lost create response where no discoverable row appears."""

    def create_session(self, intent, intent_digest: str):
        self.creates += 1
        raise RuntimeProviderUnavailable("request outcome is unknown")


class LookupUnavailableThenHealthyProvider(TimeoutAfterCommitProvider):
    """A failed orphan lookup occurs before the durable send fence."""

    def __init__(self) -> None:
        super().__init__()
        self.lookups = 0

    def find_session_by_intent(self, intent_digest: str):
        self.lookups += 1
        if self.lookups == 1:
            raise RuntimeProviderUnavailable("inventory temporarily unavailable")
        return self.by_intent.get(intent_digest)

    def create_session(self, intent, intent_digest: str):
        self.creates += 1
        session = RuntimeSessionView(
            provider="omnigent", ref="conv_after_lookup", title=intent.title,
            status="idle", agent_ref=intent.provider_agent_ref, agent_name="Codex",
            harness=intent.executor_kind, host_ref=intent.provider_host_ref, runner_ref=None,
            runner_online=None, host_online=True, archived=False, parent_ref=None,
            root_ref="conv_after_lookup", provider_project_ref=None,
            pending_elicitations=0, created_at=1, updated_at=1, observed_at=NOW,
        )
        self.by_intent[intent_digest] = session
        return session


class GoneProvider:
    name = "omnigent"

    def get_session(self, ref):
        raise RuntimeProviderNotFound(ref)


class BundledProvider:
    """In-memory proof that production create receives only a compiled bundle."""

    name = "omnigent"

    def __init__(self) -> None:
        self.creates = 0
        self.intent = None

    def find_session_by_intent(self, intent_digest: str):
        return None

    def get_host(self, ref: str):
        assert ref == "host_core"
        return RuntimeHostView(
            provider="omnigent", ref=ref, name="core", status="online", online=True,
            sandbox_provider="native", configured_harnesses=("codex-native",),
            observed_at=NOW,
        )

    def create_session(self, intent, intent_digest: str):
        self.creates += 1
        self.intent = intent
        assert intent.provider_agent_ref is None
        assert intent.agent_bundle and intent.initial_message is None
        session = RuntimeSessionView(
            provider="omnigent", ref="conv_bundle", title=intent.title,
            status="idle", agent_ref="ag_session", agent_name="OC dev",
            harness=intent.executor_kind, host_ref=None, runner_ref=None,
            runner_online=None, host_online=None, archived=False, parent_ref=None,
            root_ref="conv_bundle", provider_project_ref=None,
            pending_elicitations=0, created_at=1, updated_at=1, observed_at=NOW,
        )
        return RuntimeCreatedSession(
            session=session, agent_ref="ag_session", agent_version=1,
            agent_bundle_sha256=intent.agent_bundle_sha256,
        )

    def verify_created_session(self, ref, intent):
        assert ref == "conv_bundle" and intent.agent_bundle
        return self.create_session(intent, "verify")


def transport(method: str, url: str, headers: dict[str, str], timeout: float):
    path = "/" + url.split("/", 3)[3].split("?", 1)[0]
    fixtures = {
        "/v1/sessions/conv_existing": {
            "id": "conv_existing", "agent_id": "ag_codex", "agent_name": "Codex",
            "harness": "codex-native", "status": "running", "created_at": 1,
            "updated_at": 2, "workspace": "/must/not/persist",
            "items": [{"content": "must not persist"}],
        },
        "/v1/hosts/host_core": {
            "host_id": "host_core", "name": "core", "status": "online",
            "configured_harnesses": ["codex-native"],
        },
    }
    value = fixtures.get(path)
    return (200, json.dumps(value).encode()) if value is not None else (404, b"{}")


def application(path: Path, *, actor: RuntimeActor) -> RuntimeApplication:
    provider = OmnigentRuntimeProvider(
        "https://runtime.example.test", "token", transport=transport, clock=lambda: NOW,
    )
    return RuntimeApplication(
        provider, actor=lambda: actor, repository=ObjectDbRuntimeRepository(path), clock=lambda: NOW,
        machine_exists=lambda ref: ref in {"machine://core-host", "machine://replacement"},
        managed_create_mode="canary",
    )


def check() -> None:
    # A mode switch alone is not permission to cross managed create. Production
    # additionally requires the authoritative WorkItem/Machine compiler chain.
    with tempfile.TemporaryDirectory(prefix="oc-runtime-create-gate-") as directory:
        for mode in ("disabled", "production"):
            gated_provider = OutcomeUnknownWithoutCommitProvider()
            gated_repository = ObjectDbRuntimeRepository(Path(directory) / f"{mode}.sqlite3")
            gated = RuntimeApplication(
                gated_provider, actor=lambda: RuntimeActor("founder", founder=True),
                repository=gated_repository, clock=lambda: NOW,
                managed_create_mode=mode,
            )
            try:
                gated.create_managed_session(
                    "ag_builtin_codex", "codex-native", f"gate:{mode}",
                    project_ref="project://alpha",
                )
            except RuntimeProviderUnavailable as error:
                assert (
                    "disabled" in str(error) if mode == "disabled"
                    else "session-scoped AgentSpec" in str(error)
                )
            else:
                raise AssertionError(f"{mode} managed-create gate was bypassed")
            assert gated_provider.creates == 0
            assert gated_repository.intent("principal://founder", f"gate:{mode}") is None

    # With an explicit Host↔Machine link and active authoritative WorkItem,
    # production creates one empty Session with an atomically bound private
    # Agent. The resulting immutable receipt is what Runner later re-attests.
    with tempfile.TemporaryDirectory(prefix="oc-runtime-production-bundle-") as directory:
        bundled = BundledProvider()
        repository = ObjectDbRuntimeRepository(Path(directory) / "bundle.sqlite3")
        workitem = {
            "ref": "workitem://alpha/wi-1", "project_ref": "project://alpha",
            "status": "active", "runtime": {"board_ref": "kanban://alpha/unit"},
            "execution_policy": {
                "allowed_role_refs": ["agent://dev"],
                "allowed_executor_kinds": ["codex-native"],
                "tool_policy": {
                    "version": 1, "filesystem": "workspace-write",
                    "shell": True, "network": False,
                    "derived_from": {
                        "autonomy": "mode-a", "risk": "low",
                        "intent": "build", "kind": "engineering",
                    },
                },
            },
        }
        production = RuntimeApplication(
            bundled, actor=lambda: RuntimeActor("founder", founder=True),
            repository=repository, clock=lambda: NOW,
            machine_exists=lambda ref: ref == "machine://core-host",
            machine_platform=lambda ref: "linux" if ref == "machine://core-host" else "",
            workitem_lookup=lambda ref: json.loads(json.dumps(workitem)) if ref == workitem["ref"] else {},
            agent_spec_factory=compile_managed_agent_spec,
            managed_create_mode="production",
        )
        production.link_host("host_core", "machine://core-host")
        result = production.create_managed_session(
            None, "codex-native", "runtime:production:1",
            project_ref="project://alpha", workitem_ref=workitem["ref"],
            card_ref="card://alpha/unit/1", role_ref="agent://dev",
            provider_host_ref="host_core", title="production bundle",
            workspace="/transient/runner/only", initial_message="runner sends this later",
        )
        assert result["state"] == "bound" and bundled.creates == 1
        receipt = result["binding"]
        assert receipt["provider_agent_ref"] == "ag_session"
        assert receipt["provider_agent_version"] == 1
        assert receipt["agent_bundle_sha256"] == bundled.intent.agent_bundle_sha256
        assert receipt["agent_spec_revision"] == bundled.intent.agent_spec_revision
        assert receipt["policy_revision"] == bundled.intent.agent_policy_revision
        encoded = json.dumps(receipt)
        assert "/transient/runner/only" not in encoded and "runner sends" not in encoded

    with tempfile.TemporaryDirectory(prefix="oc-runtime-binding-") as directory:
        db = Path(directory) / "objects.sqlite3"
        unprivileged = application(db, actor=RuntimeActor(
            "alice", founder=False, allowed_projects=("alpha",),
        ))
        try:
            unprivileged.bind_session(
                "conv_existing", project_ref="project://alpha",
                idempotency_key="manual:alpha:unprivileged",
            )
        except PermissionError as error:
            assert "founder" in str(error)
        else:
            raise AssertionError("a project principal adopted a cluster-global Session id")

        app = application(db, actor=RuntimeActor("alice", founder=True))
        try:
            app.bind_session(
                "conv_existing", project_ref="project://alpha",
                placement={"workspace": "/must/not/persist"},
                idempotency_key="manual:alpha:invalid-placement",
            )
        except ValueError as error:
            assert "placement" in str(error)
        else:
            raise AssertionError("runtime binding persisted an open placement object")
        first = app.bind_session(
            "conv_existing", project_ref="project://alpha", workitem_ref="workitem://alpha/wi-1",
            card_ref="card://alpha/1", role_ref="agent://dev",
            idempotency_key="manual:alpha:conv_existing",
        )
        assert first["deduped"] is False
        binding = first["binding"]
        assert binding["relationship"] == "bound" and binding["executor_kind"] == "codex-native"
        encoded = json.dumps(binding)
        assert "/must/not/persist" not in encoded and "must not persist" not in encoded

        second = app.bind_session(
            "conv_existing", project_ref="project://alpha",
            idempotency_key="manual:alpha:conv_existing",
        )
        assert second["deduped"] is True
        assert second["binding"]["binding_id"] == binding["binding_id"]
        listed = app.bindings(project_ref="project://alpha")
        assert listed["count"] == 1

        # Runner credentials are Account-owned, so two Runner labels under one
        # Account share owner_ref.  Binding lookup must still enforce the
        # credential's live Project allow-list before snapshot or control.
        same_owner_other_project = application(db, actor=RuntimeActor(
            "alice", founder=False, allowed_projects=("beta",),
        ))
        for operation in (
            lambda: same_owner_other_project.managed_session(binding["binding_id"]),
            lambda: same_owner_other_project.interrupt_managed_session(
                binding["binding_id"], expected_revision=1,
            ),
        ):
            try:
                operation()
            except PermissionError:
                pass
            else:
                raise AssertionError(
                    "same-owner Runner crossed its credential Project allow-list"
                )

        released = app.release_binding(binding["binding_id"], expected_revision=1)
        assert released["relationship"] == "released" and released["revision"] == 2
        replayed_release = app.release_binding(
            binding["binding_id"], expected_revision=1,
        )
        assert replayed_release == released, "lost release response did not converge"

        founder = application(db, actor=RuntimeActor("alice", founder=True))
        try:
            founder.link_host("host_core", "machine://not-declared")
        except ValueError as error:
            assert "declared OC Machine" in str(error)
        else:
            raise AssertionError("an undeclared Machine was accepted for a Host link")
        created = founder.link_host("host_core", "machine://core-host")
        assert created["created"] is True and created["link"]["revision"] == 1
        same = founder.link_host("host_core", "machine://core-host")
        assert same["created"] is False
        try:
            founder.link_host("host_core", "machine://replacement")
        except RuntimeBindingConflict:
            pass
        else:
            raise AssertionError("Host identity was guessed/repaired without expected revision")
        repaired = founder.link_host(
            "host_core", "machine://replacement", expected_revision=1,
        )
        assert repaired["repaired"] is True and repaired["link"]["revision"] == 2

        with sqlite3.connect(db) as connection:
            binding_columns = {row[1] for row in connection.execute(
                "PRAGMA table_info(runtime_session_binding)"
            )}
            link_columns = {row[1] for row in connection.execute(
                "PRAGMA table_info(runtime_host_link)"
            )}
        forbidden = {"status", "last_seen", "transcript", "workspace_path", "terminal", "online",
                     "capacity", "harnesses"}
        assert not (binding_columns & forbidden), binding_columns & forbidden
        assert not (link_columns & forbidden), link_columns & forbidden

        denied = application(db, actor=RuntimeActor(
            "mallory", founder=False, allowed_projects=("beta",),
        ))
        try:
            denied.bind_session(
                "conv_existing", project_ref="project://alpha", idempotency_key="bad-scope",
            )
        except PermissionError:
            pass
        else:
            raise AssertionError("cross-project runtime binding was accepted")

    with tempfile.TemporaryDirectory(prefix="oc-runtime-intent-") as directory:
        db = Path(directory) / "objects.sqlite3"
        provider_after_timeout = TimeoutAfterCommitProvider()
        app = RuntimeApplication(
            provider_after_timeout,  # type: ignore[arg-type]
            actor=lambda: RuntimeActor("founder", founder=True),
            repository=ObjectDbRuntimeRepository(db), clock=lambda: NOW,
            managed_create_mode="canary",
        )
        first = app.create_managed_session(
            "ag_builtin_codex", "codex-native", "runtime:flow-1:card-1:execute",
            project_ref="project://alpha", workitem_ref="workitem://alpha/wi-1",
            card_ref="card://alpha/1", provider_host_ref="host_core",
            workspace="/secret/absolute/workspace", title="automated card 1",
            initial_message="secret initial card prompt",
        )
        assert first["state"] == "unknown" and first["retry_safe"] is True
        assert first["resolution"] == "reconcile_or_operator"
        assert provider_after_timeout.creates == 1
        second = app.create_managed_session(
            "ag_builtin_codex", "codex-native", "runtime:flow-1:card-1:execute",
            project_ref="project://alpha", workitem_ref="workitem://alpha/wi-1",
            card_ref="card://alpha/1", provider_host_ref="host_core",
            workspace="/secret/absolute/workspace", title="automated card 1",
            initial_message="secret initial card prompt",
        )
        assert second["state"] == "bound" and second["reconciled"] is True
        assert provider_after_timeout.creates == 1, "timeout retry created a duplicate Session"
        binding_id = second["binding"]["binding_id"]
        updated = app.update_managed_session(
            binding_id, expected_revision=1, title="renamed",
        )
        assert updated["binding"]["revision"] == 2
        interrupted = app.interrupt_managed_session(binding_id, expected_revision=2)
        assert interrupted["binding"]["revision"] == 3
        archived = app.archive_managed_session(binding_id, expected_revision=3)
        assert archived["binding"]["revision"] == 4
        deleted = app.delete_managed_session(binding_id, expected_revision=4)
        assert deleted["binding"]["relationship"] == "gone"
        duplicate_delete = app.delete_managed_session(binding_id, expected_revision=5)
        assert duplicate_delete["deduped"] is True
        try:
            app.interrupt_managed_session(binding_id, expected_revision=5)
        except RuntimeBindingConflict:
            pass
        else:
            raise AssertionError("a gone runtime Session accepted a new control")
        assert provider_after_timeout.controls == ["update", "interrupt", "archive", "delete"]
        with sqlite3.connect(db) as connection:
            intent_doc = connection.execute("SELECT doc FROM runtime_session_intent").fetchone()[0]
            binding_doc = connection.execute("SELECT doc FROM runtime_session_binding").fetchone()[0]
        assert "/secret/absolute/workspace" not in intent_doc
        assert "/secret/absolute/workspace" not in binding_doc
        assert "secret initial card prompt" not in intent_doc
        assert "secret initial card prompt" not in binding_doc

    # Binding + Intent finalization is one transaction.  Force the second
    # write to fail and prove the preceding Binding insert is rolled back.
    with tempfile.TemporaryDirectory(prefix="oc-runtime-atomic-finalize-") as directory:
        db = Path(directory) / "objects.sqlite3"
        repository = ObjectDbRuntimeRepository(db)
        intent = RuntimeSessionIntent(
            owner_ref="principal://founder", idempotency_key="atomic-finalize",
            intent_digest="a" * 64, binding_draft={"executor_kind": "codex-native"},
            created_at=NOW, updated_at=NOW,
        )
        reserved, won = repository.reserve_intent(intent)
        assert won is True
        binding = ManagedSessionBinding(
            binding_id="rtb_" + "a" * 32, owner_ref=intent.owner_ref,
            provider_session_ref="session_atomic", origin="automated",
            project_ref="project://alpha", executor_kind="codex-native",
            idempotency_key=intent.idempotency_key, created_at=NOW,
        )
        with sqlite3.connect(db) as connection:
            connection.execute(
                "CREATE TRIGGER fail_runtime_intent_finalize BEFORE UPDATE "
                "ON runtime_session_intent BEGIN SELECT RAISE(ABORT, 'fault injection'); END"
            )
        try:
            repository.finalize_intent(binding, expected_revision=reserved.revision, updated_at=NOW)
        except RuntimeBindingConflict:
            pass
        else:
            raise AssertionError("fault-injected finalization unexpectedly committed")
        assert repository.binding_by_idempotency(intent.owner_ref, intent.idempotency_key) is None
        assert repository.intent(intent.owner_ref, intent.idempotency_key).state == "requested"
        with sqlite3.connect(db) as connection:
            connection.execute("DROP TRIGGER fail_runtime_intent_finalize")
        landed, completed = repository.finalize_intent(
            binding, expected_revision=reserved.revision, updated_at=NOW,
        )
        assert landed.binding_id == binding.binding_id and completed.state == "bound"
        same, same_intent = repository.finalize_intent(
            binding, expected_revision=reserved.revision, updated_at=NOW,
        )
        assert same.binding_id == binding.binding_id and same_intent.state == "bound"

    # If Provider inventory is down before the send fence, the reservation
    # remains retryable and the eventual healthy request performs one POST.
    with tempfile.TemporaryDirectory(prefix="oc-runtime-prefence-") as directory:
        db = Path(directory) / "objects.sqlite3"
        flaky = LookupUnavailableThenHealthyProvider()
        app = RuntimeApplication(
            flaky, actor=lambda: RuntimeActor("founder", founder=True),
            repository=ObjectDbRuntimeRepository(db), clock=lambda: NOW,
            managed_create_mode="canary",
        )
        create_args = dict(
            provider_agent_ref="ag_builtin_codex", executor_kind="codex-native",
            idempotency_key="pre-fence-retry", project_ref="project://alpha",
            provider_host_ref="host_core", workspace="/workspace",
        )
        try:
            app.create_managed_session(**create_args)
        except RuntimeProviderUnavailable:
            pass
        else:
            raise AssertionError("unavailable pre-fence lookup unexpectedly succeeded")
        reserved = ObjectDbRuntimeRepository(db).intent(
            "principal://founder", "pre-fence-retry"
        )
        assert reserved is not None and reserved.dispatch_state == "reserved"
        recovered = app.create_managed_session(**create_args)
        assert recovered["state"] == "bound" and flaky.creates == 1

    # After the send fence, even repeated absence from Provider inventory is
    # ambiguous: retrying the client call may reconcile, but never re-POSTs.
    with tempfile.TemporaryDirectory(prefix="oc-runtime-unknown-") as directory:
        db = Path(directory) / "objects.sqlite3"
        lost = OutcomeUnknownWithoutCommitProvider()
        app = RuntimeApplication(
            lost, actor=lambda: RuntimeActor("founder", founder=True),
            repository=ObjectDbRuntimeRepository(db), clock=lambda: NOW,
            managed_create_mode="canary",
        )
        create_args = dict(
            provider_agent_ref="ag_builtin_codex", executor_kind="codex-native",
            idempotency_key="outcome-unknown", project_ref="project://alpha",
            provider_host_ref="host_core", workspace="/workspace",
        )
        first = app.create_managed_session(**create_args)
        second = app.create_managed_session(**create_args)
        assert first["state"] == second["state"] == "unknown"
        assert lost.creates == 1, "unknown create outcome was re-POSTed"

    with tempfile.TemporaryDirectory(prefix="oc-runtime-reconcile-") as directory:
        db = Path(directory) / "objects.sqlite3"
        repository = ObjectDbRuntimeRepository(db)
        relationship = ManagedSessionBinding(
            binding_id="rtb_" + "b" * 32, owner_ref="principal://founder",
            provider_session_ref="gone_session", origin="reconciled",
            project_ref="project://alpha", executor_kind="codex",
            idempotency_key="reconcile-gone", created_at=NOW,
        )
        repository.put_binding(relationship)
        app = RuntimeApplication(
            GoneProvider(), actor=lambda: RuntimeActor("founder", founder=True),
            repository=repository, clock=lambda: NOW,
        )
        result = app.reconcile_bindings()
        assert result["results"][0]["state"] == "gone"
        landed = repository.binding("principal://founder", relationship.binding_id)
        assert landed is not None and landed.relationship == "gone"
        assert landed.last_control_receipt["action"] == "reconcile"


if __name__ == "__main__":
    check()
    print("runtime bindings: idempotency, CAS, explicit Host identity, no live-truth columns pass")
