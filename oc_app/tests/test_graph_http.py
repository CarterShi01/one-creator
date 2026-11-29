"""Parent-run native Journal/SQL/loopback HTTP journeys; no deployed policy claim."""

from __future__ import annotations

import asyncio
import json
import os
import socket
import tempfile
import threading
import unittest
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import contexture
import httpx2 as httpx
import uvicorn
from contexture.application.managed import GraphOwner
from contexture.application.managed_releases import (
    PROJECTION_NAME,
    ReleaseIntentCoordinator,
    release_projection,
)
from contexture.application.managed_runtime import ManagedRuntime
from contexture.application.managed_serving import LocalServingCoordinator
from contexture.core.graph.errors import GraphError
from contexture.core.graph.policy import AdmissionDecision, VerifiedContext
from contexture.core.principal import Principal, current_principal
from contexture.server import Auth
from contexture.server.managed_journal import FileJournal, managed_schema

from oc_app.bootstrap.graph_http import ManagedHttpApiApplication, TrustedHttpContexts
from oc_app.bootstrap.graph_native import NativeGraphProvider, NativeTransportEvidence
from oc_app.bootstrap.owner_import import initialize_empty
from oc_app.bootstrap.services import ApplicationServices
from oc_app.http_api.application import build_http_api
from oc_app.http_api.routes import ApiRoute
from oc_app.modules.account.adapters import users
from oc_app.modules.account.adapters.session_tokens import (
    AccountSessionTokenVerifier,
    issue,
)
from oc_app.modules.authorization.adapters import (
    LegacyAccountImporter,
    SqlAuthorizationRepository,
)
from oc_app.modules.system.distribution.application.service import DistributionApplication
from oc_app.modules.project.adapters.objectdb_repository import (
    ObjectDbProjectRepository,
)
from oc_app.platform.http import BearerAuthenticator
from oc_app.platform.http.operations import execute_operation, operation_scope
from oc_app.tests.account_sql_fixture import account_store, bind
from oc_app.tests.test_graph_bootstrap import LATER
from oc_app.tests.test_graph_native import GENERATION_ONE, GENERATION_TWO
from oc_app.tests.test_graph_team import fixture

SECRET = "http-fixture-only-signing-key-not-production-credentials"
NOW = "2026-11-06T00:00:00Z"


@asynccontextmanager
async def journey(*, team_root=False):
    _, bridge, initial, catalog, _, host, _ = fixture(team_root=team_root)
    schema = managed_schema()
    with (
        tempfile.TemporaryDirectory(prefix="oc-http-native-", dir="/tmp") as directory,
        patch.dict(os.environ, {
            "OC_RUNTIME_PROFILE": "personal",
            "OC_ACCOUNT_SESSION_SECRET": SECRET,
            "OC_AUTHORIZATION_ENFORCED": "1",
        }),
        FileJournal.open(Path(directory) / "journal", schema=schema) as journal,
    ):
        store = account_store(Path(directory) / "oc.db")
        # account_store explicitly initializes the registered SQL migrations,
        # including Project. Fresh Project rows have no owner_import dataset;
        # their real owner API creates the scope through live Authorization.
        projects = ObjectDbProjectRepository(factory=store.factory)
        assert projects.projects() == []
        with bind(store):
            account = users.ensure_owner("actor")["user"]
            accounts = users.list_users()["users"]
        importer = LegacyAccountImporter(SqlAuthorizationRepository(factory=store.factory))
        plan = importer.plan(tenant_id="tenant", accounts=accounts, now=NOW)
        importer.apply(plan, approved_digest=plan.source_digest, activated_at=NOW)
        services = ApplicationServices(
            goal_db_path=Path(directory) / "oc.db", storage_root=directory,
            tenant_id="tenant", authorization_enforced=True, team_catalog=catalog,
        )
        initialize_empty(dataset="team", factory=services.relational)
        token = issue(account, secret=SECRET, ttl_seconds=300)
        authenticator = BearerAuthenticator(Auth(
            issuer="fixture", resource="http-fixture",
            verifier=AccountSessionTokenVerifier(SECRET, store),
        ))
        state = SimpleNamespace(
            selection=frozenset({"profile-id", "skill-id", "tool-id"} | ({"team-id"} if team_root else set())),
            revoked=False, authority_denied=False, alternate=False,
        )

        def resolve(principal):
            access = services.access_resolver(principal.subject, principal)
            if state.revoked:
                raise PermissionError("fixture_routing_revoked")
            # Explicit test Host graph policy; live business access is NOT a
            # production graph-policy adapter or client-supplied permission.
            verified = VerifiedContext(
                access.principal_id, access.tenant_id,
                str(access.permission_revision), frozenset(),
            )
            return NativeTransportEvidence(
                verified, (Principal(subject="other") if state.alternate else principal),
                state.selection,
            )

        contexts = TrustedHttpContexts(resolve)
        owner = GraphOwner(
            journal, identities=host, admission=host, authority_fence=host,
            approvals=host, clock=lambda: NOW,
            projections={PROJECTION_NAME: release_projection()},
        )
        seed = {
            "schema": "contexture.bootstrap/v1", "graph_id": initial.plan.definition.graph_id,
            "expected_revision": "0", "seed": {"inline": initial.plan.definition.as_json()},
            "approval_ref": "approved", "idempotency_key": "http-seed",
            "reason": "Approved local HTTP fixture", "correlation_id": "http",
        }
        owner.commit_bootstrap(owner.preview_bootstrap(seed, expires_at=LATER))
        provider = NativeGraphProvider(graph_id=initial.plan.definition.graph_id, bridge=bridge)
        intents = ReleaseIntentCoordinator(owner, manifests=provider)

        def release(epoch):
            snapshot = owner.read(initial.plan.definition.graph_id)
            compiled = provider.compile(snapshot)
            intents.request({
                "schema": "contexture.release-request/v1",
                "graph_id": initial.plan.definition.graph_id, "target_id": "service",
                "revision": snapshot.revision, "definition_digest": snapshot.definition_digest,
                "manifest_digest": compiled.manifest.manifest_digest,
                "expected_desired_epoch": str(epoch), "idempotency_key": f"http-release-{epoch}",
                "policy": "exact", "reason": "Fixture", "approval_ref": "approved",
            })

        class Authority:
            async def verify(self, request):
                return AdmissionDecision(
                    not state.authority_denied, contexts.current().authority_revision,
                    frozenset(request.current_index.definition.nodes),
                )

        class MaterialRelease:
            """Trusted injected material generator, not the prebuilt release catalog."""

            def bundle(self, target, manifest):
                services.project_api.get_project("demo")
                profile = services.team_api.get_role(target)
                body = catalog.profile_body(target)
                assert body is not None
                skills = {}
                for identity in profile["graph_version"]["skill_node_ids"]:
                    program = catalog.skill_body(identity)
                    assert program is not None
                    skills[identity] = program.decode()
                return json.dumps({
                    "profile": profile, "body": body.decode(),
                    "skills": skills,
                    "assignment": services.team_api.resolve_assignment("demo", target),
                    "types": services.team_api.resolve_project_types([target]),
                }, sort_keys=True).encode()

            def manifest(self, target, channel):
                return self.bundle(target, True)

            def artifact(self, digest):
                return self.bundle("worker", False)

        services.distribution_api = DistributionApplication(
            MaterialRelease(), services.distribution_api.launcher_renderer,
        )
        surface = build_http_api(services, authenticator)
        # Test-only explicit translation to existing owner APIs. Production
        # assignment/material consumers are Work, TeamOps and Distribution.
        surface.module_routes.routes += (
            ApiRoute("GET", "/v1/fixture/assignment", "team_api", "resolve_assignment"),
            ApiRoute("GET", "/v1/fixture/role", "team_api", "get_role"),
            # Projects are created by the Agent's project/create action; the
            # human POST /v1/projects route is gone (round two, 01-4).
            ApiRoute("POST", "/v1/fixture/project", "project_api", "upsert_project", 201),
        )
        async with bridge.channels.lifespan():
            coordinator = LocalServingCoordinator(
                owner, graph_id=initial.plan.definition.graph_id, target_id="service",
                instance_id="http-fixture", boot_id=GENERATION_TWO, provider=provider,
            )
            runtime = ManagedRuntime(coordinator, contexts=contexts, authority=Authority(),
                                     adapters=bridge.execution)
            app = ManagedHttpApiApplication(
                surface, runtime=runtime, team_catalog=catalog, contexts=contexts,
            )
            release(0)
            await coordinator.prepare(attempt_id=GENERATION_ONE, generation_id=GENERATION_ONE)
            try:
                yield SimpleNamespace(
                    app=app, runtime=runtime, catalog=catalog, contexts=contexts,
                    owner=owner, coordinator=coordinator, release=release,
                    services=services, state=state, token=token, surface=surface,
                    store=store,
                )
            finally:
                await coordinator.shutdown()
                owner.close()
                services.relational.close_pooled()
                store.factory.close_pooled()


async def request(app, *, path="/v1/team/roster", method="GET", token="", body=None,
                  messages=None, headers=()):
    sent = [] if messages is None else messages
    raw = json.dumps(body or {}).encode()

    async def receive():
        return {"type": "http.request", "body": raw, "more_body": False}

    async def send(message):
        sent.append(message)

    await app.try_handle({
        "type": "http", "method": method, "path": path.partition("?")[0],
        "query_string": path.partition("?")[2].encode(),
        "headers": list(headers) + (
            [(b"authorization", f"Bearer {token}".encode())] if token else []
        ),
    }, receive, send)
    status = sent[0]["status"]
    value = b"".join(message.get("body", b"") for message in sent)
    return status, json.loads(value or b"{}")


class OperationExecutorTests(unittest.IsolatedAsyncioTestCase):
    async def test_legacy_thread_bound_principal_payload_and_async_return(self):
        principal = Principal(subject="actor")
        main = threading.get_ident()

        def call():
            self.assertNotEqual(threading.get_ident(), main)
            self.assertEqual(current_principal(), principal)

            async def result():
                self.assertEqual(current_principal(), principal)
                return {"payload": 1}

            return result()

        self.assertEqual(await execute_operation(principal, call), {"payload": 1})

    async def test_executor_rejects_cross_task_identity_and_escaped_scope(self):
        from contextvars import copy_context

        principal = Principal(subject="actor")
        with operation_scope(principal, asyncio.to_thread):
            escaped = copy_context()
            with self.assertRaises(PermissionError):
                await asyncio.create_task(execute_operation(principal, lambda: 1))
            with self.assertRaises(PermissionError):
                await execute_operation(Principal(subject="other"), lambda: 1)
        task = escaped.run(asyncio.create_task, execute_operation(principal, lambda: 1))
        with self.assertRaises(PermissionError):
            await task


class ManagedHttpJourneyTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_team_project_type_assignment_material_and_domain_denial(self):
        async with journey() as j:
            status, roster = await request(j.app, token=j.token)
            self.assertEqual(status, 200)
            version = roster["roles"][0]["graph_version"]
            status, project = await request(j.app, method="POST", path="/v1/fixture/project",
                token=j.token, body={"slug": "demo", "title": "Demo", "description": "Fixture",
                                     "types": ["worker"]})
            self.assertEqual(status, 201)
            self.assertEqual(project["type_roles"][0]["graph_version"], version)
            status, assignment = await request(j.app, token=j.token,
                path="/v1/fixture/assignment?project=demo&assignee=worker")
            self.assertEqual(status, 200)
            self.assertEqual(assignment["profile"]["graph_version"], version)
            status, role = await request(j.app, token=j.token, path="/v1/fixture/role?name=worker")
            self.assertEqual(status, 200)
            self.assertEqual(role["graph_version"], version)
            status, _ = await request(j.app, token=j.token, method="POST",
                path="/v1/fixture/project", body={"slug": "invisible", "expected_revision": 1})
            self.assertEqual(status, 403)

    async def test_generation_publish_during_worker_keeps_old_response_then_fresh(self):
        async with journey() as j:
            # Establish the owner-authorized Project used by Distribution.
            status, _ = await request(j.app, method="POST", path="/v1/fixture/project",
                token=j.token, body={"slug": "demo", "title": "Demo", "description": "Fixture",
                                     "types": ["worker"]})
            self.assertEqual(status, 201)
            entered, finish = threading.Event(), threading.Event()
            original = j.services.team_api.list_roster

            def held():
                value = original()
                entered.set()
                if not finish.wait(10):
                    raise RuntimeError("fixture_worker_timeout")
                return value

            with patch.object(type(j.services.team_api), "list_roster", lambda self: held()):
                old = asyncio.create_task(request(j.app, token=j.token))
                try:
                    self.assertTrue(await asyncio.to_thread(entered.wait, 10))
                    transaction = {
                        "schema": "contexture.transaction/v1",
                        "graph_id": "oc.runtime.team-fixture", "base_revision": "1",
                        "idempotency_key": "http-rename", "reason": "Approved upgrade",
                        "approval_ref": "approved", "correlation_id": "http-upgrade",
                        "commands": [
                            {"op": "rename_node", "node_id": "profile-id", "new_name": "renamed"},
                            {"op": "create_node", "node": {
                                "node_id": "extra-id", "kind": "skill", "name": "extra",
                                "description": "New skill", "instruction_template": {
                                    "parts": [{"kind": "Text", "text": "New accepted skill"}]},
                            }},
                            {"op": "attach_node", "node_id": "extra-id", "target": {
                                "parent_id": "profile-id", "slot": "skills", "position": 1}},
                        ],
                    }
                    j.owner.commit(j.owner.preview(transaction, expires_at=LATER))
                    j.release(1)
                    await j.coordinator.prepare(attempt_id=GENERATION_TWO,
                                                generation_id=GENERATION_TWO)
                    j.state.selection |= {"extra-id"}
                    self.assertFalse(old.done())
                finally:
                    finish.set()
                status, retained = await old
            self.assertEqual(status, 200)
            self.assertEqual(retained["roles"][0]["graph_version"]["generation_uuid"], GENERATION_ONE)
            self.assertEqual(retained["roles"][0]["skills"], ["procedure"])
            status, fresh = await request(j.app, token=j.token)
            self.assertEqual(status, 200)
            self.assertEqual(fresh["roles"][0]["name"], "worker")
            self.assertEqual(fresh["roles"][0]["graph_version"]["revision"], "2")
            self.assertEqual(fresh["roles"][0]["graph_version"]["generation_uuid"], GENERATION_TWO)
            self.assertEqual(fresh["roles"][0]["skills"], ["extra", "procedure"])
            status, bundle = await request(j.app, token=j.token, path="/bundle/worker")
            self.assertEqual(status, 200)
            self.assertEqual(bundle["profile"], fresh["roles"][0])
            self.assertIn(GENERATION_TWO, bundle["body"])
            self.assertEqual(bundle["skills"]["extra-id"], "New accepted skill")
            self.assertEqual(bundle["assignment"]["profile"], bundle["profile"])
            self.assertEqual(bundle["types"]["required_roles"][0]["graph_version"],
                             bundle["profile"]["graph_version"])

    async def test_revoked_thread_result_never_emits_success(self):
        async with journey() as j:
            original = j.services.team_api.list_roster

            def revoke():
                result = original()
                j.state.revoked = True
                return result

            with patch.object(type(j.services.team_api), "list_roster", lambda self: revoke()):
                status, value = await request(j.app, token=j.token)
            self.assertEqual(status, 403)
            self.assertNotIn("roles", value)

    async def test_disclosed_selection_revocation_in_worker_is_forbidden_not_success(self):
        async with journey() as j:
            original = j.services.team_api.list_roster

            def revoke():
                result = original()
                j.state.selection = frozenset()
                return result

            with patch.object(type(j.services.team_api), "list_roster", lambda self: revoke()):
                status, value = await request(j.app, token=j.token)
            self.assertEqual(status, 403)
            self.assertNotIn("roles", value)

    async def test_core_authority_exit_fence_prevents_buffered_success(self):
        async with journey() as j:
            original = j.services.team_api.list_roster

            def revoke():
                result = original()
                j.state.authority_denied = True
                return result

            with patch.object(type(j.services.team_api), "list_roster", lambda self: revoke()):
                status, value = await request(j.app, token=j.token)
            self.assertEqual(status, 403)
            self.assertNotIn("roles", value)

    async def test_real_account_epoch_revocation_during_worker(self):
        async with journey() as j:
            original = j.services.team_api.list_roster

            def revoke():
                result = original()
                with bind(j.store):
                    users.revoke_sessions("actor")
                return result

            with patch.object(type(j.services.team_api), "list_roster", lambda self: revoke()):
                status, value = await request(j.app, token=j.token)
            self.assertEqual(status, 403)
            self.assertNotIn("roles", value)
            status, _ = await request(j.app, token=j.token)
            self.assertEqual(status, 401)

    async def test_controller_reauthentication_cannot_rebind_different_identity(self):
        async with journey() as j:
            authenticate = j.app.module_routes.authenticate
            original = type(authenticate).__call__
            count = 0

            async def changed(request):
                nonlocal count
                count += 1
                value = await original(authenticate, request)
                return value if count == 1 else Principal(subject="other")

            # Both entry and actual query controller reauthenticate via the
            # shared wrapper. A changed transport principal cannot run work.
            with (
                patch.object(type(authenticate), "__call__", lambda self, value: changed(value)),
                patch.object(type(j.services.team_api), "list_roster",
                             side_effect=AssertionError("identity mismatch ran business")),
            ):
                status, value = await request(j.app, token=j.token)
            self.assertEqual(status, 403)
            self.assertNotIn("roles", value)

    async def test_http_selection_headers_do_not_supply_graph_authority(self):
        async with journey() as j:
            j.state.selection = frozenset({"tool-id"})
            status, value = await request(j.app, token=j.token,
                headers=((b"contexture-select", b"*"), (b"x-graph-selection", b"*")))
            self.assertEqual(status, 200)
            self.assertEqual(value, {
                "count": 0, "roles": [], "business_roles": [], "profiles": [],
                "candidates": [], "groups": {"内置": 0, "我沉淀的": 0, "培养中": 0},
            })

    async def test_unavailable_build_node_does_not_deny_unrelated_catalog_routes(self):
        async with journey() as j:
            # A build may briefly know an additive core identity before an old
            # accepted graph has been migrated.  The deployment gate must fix
            # that mismatch, but it must not make the entire catalog request
            # an all-or-nothing selector and turn unrelated pages into 403s.
            j.state.selection |= {"future-build-node"}
            status, value = await request(j.app, token=j.token)
            self.assertEqual(status, 200)
            self.assertEqual(value["roles"][0]["name"], "worker")

    async def test_declared_http_consumers_share_scope_and_async_return(self):
        async with journey() as j:
            consumers = (
                ("GET", "/v1/work/tasks"),
                ("POST", "/v1/work/tasks"),
                ("POST", "/v1/work/lease/control"),
                ("GET", "/v1/work/lease"),
                ("GET", "/v1/team/drafts"),
                ("GET", "/v1/work/context"),
                ("GET", "/v1/distribution/targets/worker/manifest"),
                ("HEAD", "/v1/distribution/artifacts/fixture"),
            )
            for method, path in consumers:
                self.assertTrue(j.app.requires_catalog({"method": method, "path": path}), path)
            original = j.services.team_api.list_roster

            async def async_read(self):
                await asyncio.sleep(0)
                return original()

            with patch.object(type(j.services.team_api), "list_roster", async_read):
                status, value = await request(j.app, token=j.token)
            self.assertEqual(status, 200)
            self.assertEqual(value["roles"][0]["graph_version"]["generation_uuid"], GENERATION_ONE)

    async def test_missing_invalid_credential_live_identity_mismatch_and_scope(self):
        async with journey() as j:
            for token in ("", "invalid"):
                status, _ = await request(j.app, token=token)
                self.assertEqual(status, 401)
            kind_auth = j.app.module_routes.authenticate
            denied = kind_auth.denied
            kind_auth.denied = denied | {"account_session"}
            status, _ = await request(j.app, token=j.token)
            self.assertEqual(status, 401)
            kind_auth.denied = denied
            bearer = kind_auth.authenticate
            original_auth = bearer.auth
            bearer.auth = Auth(
                issuer="fixture", resource="http-fixture",
                verifier=original_auth.verifier, required_scopes=("fixture:ungranted",),
            )
            status, _ = await request(j.app, token=j.token)
            self.assertEqual(status, 401)
            bearer.auth = original_auth
            j.state.alternate = True
            status, _ = await request(j.app, token=j.token)
            self.assertEqual(status, 403)
            with self.assertRaises(GraphError):
                j.catalog.profiles()
            with self.assertRaises(GraphError):
                j.contexts.current()

    async def test_response_budget_suppresses_success(self):
        async with journey() as j:
            j.app.maximum_response_bytes = 64
            status, value = await request(j.app, token=j.token)
            self.assertEqual(status, 413)
            self.assertNotIn("roles", value)

    async def test_repeated_cancellation_joins_worker_and_drain_without_response(self):
        async with journey() as j:
            entered, finish, ended = threading.Event(), threading.Event(), threading.Event()
            original = j.services.team_api.list_roster

            def held():
                result = original()
                entered.set()
                if not finish.wait(10):
                    raise RuntimeError("fixture_worker_timeout")
                ended.set()
                return result

            sent = []
            with patch.object(type(j.services.team_api), "list_roster", lambda self: held()):
                task = asyncio.create_task(request(j.app, token=j.token, messages=sent))
                try:
                    self.assertTrue(await asyncio.to_thread(entered.wait, 10))
                    task.cancel()
                    await asyncio.sleep(0)
                    task.cancel()
                    drain = asyncio.create_task(j.coordinator.shutdown())
                    await asyncio.sleep(0.05)
                    self.assertFalse(task.done())
                    self.assertFalse(drain.done())
                    self.assertEqual(sent, [])
                finally:
                    finish.set()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                await drain
            self.assertTrue(ended.is_set())
            self.assertEqual(sent, [])

    async def test_public_and_infinite_stream_routes_do_not_acquire_graph(self):
        async with journey() as j:
            scopes = [
                ("GET", "/setup"), ("GET", "/oc"), ("GET", "/v1/account/self"),
                ("GET", "/v1/notifications/stream"), ("GET", "/v1/messages/stream"),
                ("POST", "/v1/account/hosting/registrations"),
            ]
            for method, path in scopes:
                self.assertFalse(j.app.requires_catalog({"method": method, "path": path}), path)
            async def stream(scope, receive, send):
                await send({"type": "http.response.start", "status": 200, "headers": []})
                await send({"type": "http.response.body", "body": b"event", "more_body": True})
                return True
            with patch.object(type(j.surface.notifications), "try_handle",
                              lambda self, scope, receive, send: stream(scope, receive, send)):
                sent = []
                async def send(message):
                    sent.append(message)
                await j.app.try_handle({
                    "method": "GET", "path": "/v1/notifications/stream",
                }, None, send)
                self.assertTrue(sent[-1]["more_body"])

    async def test_actual_loopback_uvicorn_http(self):
        async with journey() as j:
            async def asgi(scope, receive, send):
                await j.app.try_handle(scope, receive, send)

            with socket.socket() as listener:
                listener.bind(("127.0.0.1", 0))
                listener.listen()
                port = listener.getsockname()[1]
                server = uvicorn.Server(uvicorn.Config(
                    asgi, log_level="error", lifespan="off", timeout_graceful_shutdown=5,
                ))
                serving = asyncio.create_task(server.serve(sockets=[listener]))
                try:
                    for _ in range(200):
                        if server.started:
                            break
                        if serving.done():
                            await serving
                            self.fail("loopback listener did not start")
                        await asyncio.sleep(0.01)
                    self.assertTrue(server.started)
                    async with httpx.AsyncClient(base_url=f"http://127.0.0.1:{port}") as client:
                        response = await client.get("/v1/team/roster", headers={
                            "authorization": f"Bearer {j.token}",
                        })
                        self.assertEqual(response.status_code, 200)
                        self.assertEqual(response.json()["roles"][0]["graph_version"][
                            "generation_uuid"], GENERATION_ONE)
                        denied = await client.get("/v1/team/roster")
                        self.assertEqual(denied.status_code, 401)
                finally:
                    server.should_exit = True
                    await serving


if __name__ == "__main__":
    unittest.main()
