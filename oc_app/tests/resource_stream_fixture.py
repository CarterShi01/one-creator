"""Loopback-only MCP/owner/SSE integration fixture, not a deployed policy claim."""

import argparse
import asyncio
import json
import hmac
from pathlib import Path
import socket
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from contexture import Channels, Contexture, Role, Tool
from contexture.core.principal import current_principal
from contexture.server import Auth, ContextureOptions, compile_application
import uvicorn

from oc_app.capabilities.access import services
from oc_app.hosts.service.mcp import build_mcp_surface
from oc_app.http_api.changes import ChangeStreamHttpApplication
from oc_app.http_api.message import MessageHttpApplication
from oc_app.http_api.project import ProjectHttpQuery
from oc_app.http_api.routes import HUMAN_ROUTES
from oc_app.http_api.routing import ModuleRouteHttpApplication
from oc_app.modules.automation.router import AutomationActor, AutomationApplication, SqlAutomationRepository
from oc_app.modules.automation.inbox.domain import is_external, module_of
from oc_app.http_api.space import SpaceHttpApplication
from oc_app.modules.space.application.watcher import SpaceChangeWatcher
from oc_app.modules.account.adapters import credentials, users
from oc_app.modules.account.domain.permissions import effective_permissions
from oc_app.modules.account.adapters.credentials import AccountCredentialTokenVerifier
from oc_app.modules.account.adapters.session_tokens import AccountSessionTokenVerifier, CompositeTokenVerifier, issue
from oc_app.modules.automation.inbox import BoundMessageSink, MessageActor, MessageApplication, ObjectDbMessageRepository
from oc_app.platform.http import BearerAuthenticator, send_json, web_request
from oc_app.platform.http.authentication import request_credential
from oc_app.platform.resource_changes import ChangePublisher
from oc_app.tests.account_sql_fixture import account_store, bind
from oc_app.tests.check_space import Space

SECRET = "local-resource-stream-fixture-not-a-production-signing-key"
NOW = "2026-11-12T12:00:00Z"


class PublishMessage(Tool):
    def __init__(self):
        super().__init__(name="publish-message", description="Publish a fixture producer fact.")

    async def invoke(self, key: str, attention: bool = False) -> dict:
        return services(self).message_sink.publish(
            source_event_key=key, message_type="work.lease.blocked" if attention else "work.lease.completed",
            summary=f"MCP 实时消息 {key}", occurred_at=NOW,
        )


class FixtureRole(Role):
    def __init__(self):
        super().__init__(name="fixture", description="Offline integration fixture.",
                         instructions="Publish only the explicit local acceptance fixture.",
                         tools=[PublishMessage(), ExternalFileEdit()])


class ExternalFileEdit(Tool):
    def __init__(self):
        super().__init__(name="external-file", description="Edit only the fixture's ordinary file, outside all OC owner writes.")

    async def invoke(self, body: str, card: bool = False) -> dict:
        note = services(self).space_file
        target = note.parent.parent / "project.md" if card else note
        target.write_text(body)
        return {"ok": True}


async def run(port: int):
    with TemporaryDirectory(prefix="oc-resource-stream-") as directory:
        store = account_store(Path(directory) / "oc.db")
        with bind(store):
            account = users.ensure_owner("stream-owner")["user"]
            token = credentials.issue("stream-agent", owner="stream-owner", engine="mcp")["token"]
            device = credentials.issue("stream-desktop", owner="stream-owner", engine="client", kind="app_session")["token"]
        session = issue(account, secret=SECRET, ttl_seconds=300)
        publisher = ChangePublisher()
        space = Space(Path(directory) / "space")
        space.project("watch")
        space.space.changes = publisher
        space.projects.changes = publisher
        space.projects.write_resource("project://watch", ref="resources/note.md", body="watcher-before")
        space_file = Path(space.space.folder.watch_path()) / "projects" / "watch" / "resources" / "note.md"
        watcher = SpaceChangeWatcher(space.space.folder.watch_path(), publisher)
        messages = MessageApplication(
            ObjectDbMessageRepository(factory=store.factory),
            actor=lambda: MessageActor(current_principal().subject),
            clock=lambda: NOW, principal_exists=lambda ref: ref == "principal://stream-owner",
            changes=publisher,
        )
        # 自动化 reads the same messages: who each one waits for, and what the bell shows.
        idle = SimpleNamespace(
            dispatch_status=lambda project=None: {"held": [], "projects": [], "agents": [], "settings": {}},
            get_task=lambda task_id, **_: {"status": "done"},
        )
        automation = AutomationApplication(
            repository=SqlAutomationRepository(factory=store.factory), messages=messages,
            work=idle, leases=idle,
            actor=lambda: AutomationActor(current_principal().subject),
            clock=lambda: NOW, module_of=module_of, external=is_external, changes=publisher,
        )
        service = SimpleNamespace(
            message_api=messages, automation_api=automation,
            message_sink=BoundMessageSink(messages, "work.dispatch", lambda: "principal://stream-owner"),
            space_file=space_file,
        )

        class Runtime(Channels):
            def __init__(self):
                self.services = service

            async def open(self):
                await self.enter(watcher.lifespan())

        compiled = compile_application(Contexture(name="stream-fixture", roots=(FixtureRole,), channels=Runtime))
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", port))
            listener.listen()
            origin = f"http://127.0.0.1:{listener.getsockname()[1]}"
            mcp = build_mcp_surface(compiled, ContextureOptions(
                transport="streamable-http",
                auth=Auth(verifier=AccountCredentialTokenVerifier(store=store), issuer=origin, resource=f"{origin}/mcp"),
                sdk_overrides={"json_response": True},
            ))
            authenticate = BearerAuthenticator(Auth(
                verifier=CompositeTokenVerifier((
                    AccountSessionTokenVerifier(SECRET, store),
                    AccountCredentialTokenVerifier(store=store),
                )), issuer=origin, resource=origin,
            ))
            changes = ChangeStreamHttpApplication(authenticate, publisher, heartbeat_seconds=.5)
            message_http = MessageHttpApplication(authenticate, messages)
            automation_http = ModuleRouteHttpApplication(authenticate, service, tuple(
                route for route in HUMAN_ROUTES if route.channel == "automation_api"
            ))
            space_http = SpaceHttpApplication(authenticate, space.space)
            project_http = ProjectHttpQuery(authenticate, space.projects)
            reads = {}
            streams = {"active": 0, "total": 0, "peak": 0}

            async def handle(scope, receive, send):
                path = scope.get("path")
                if path == "/_fixture/stats":
                    supplied, _ = request_credential(web_request(scope))
                    if not hmac.compare_digest(supplied or "", token):
                        await send_json(send, 401, {"error": "unauthorized"})
                    else:
                        await send_json(send, 200, {**reads, "_streams": dict(streams)})
                    return True
                if path == "/_fixture/reset":
                    supplied, _ = request_credential(web_request(scope))
                    if not hmac.compare_digest(supplied or "", token):
                        await send_json(send, 401, {"error": "unauthorized"})
                    else:
                        publisher.resync(reason="source_unavailable")
                        await send_json(send, 200, {"ok": True})
                    return True
                if path == "/_fixture/shutdown":
                    supplied, _ = request_credential(web_request(scope))
                    if not hmac.compare_digest(supplied or "", token):
                        await send_json(send, 401, {"error": "unauthorized"})
                    else:
                        publisher.close()
                        server.should_exit = True
                        await send_json(send, 200, {"ok": True})
                    return True
                if path == "/v1/server-info":
                    await send_json(send, 200, {"schema": "oc.server-info/1", "api_contract": 1, "product_version": "fixture"})
                    return True
                if path == "/v1/actions":
                    await send_json(send, 200, {"schema": "oc.actions/1", "actions": []})
                    return True
                if path == "/v1/me":
                    principal = await authenticate(web_request(scope))
                    await send_json(send, 200, {
                        "login_required": True, "authed": principal is not None,
                        "principal": None if principal is None else {
                            "id": principal.subject, "kind": "account",
                            # The account row no longer carries permissions (round two, 06-F16):
                            # the fixture owner holds every permission of the test composition.
                            "permissions": sorted(effective_permissions(account)), "projects": [],
                            "permission_revision": 1, "access_revision": 0,
                        },
                    })
                    return True
                if await changes.try_handle(scope, receive, send):
                    return True
                if await space_http.try_handle(scope, receive, send):
                    return True
                if await project_http.try_handle(scope, send):
                    return True
                if await automation_http.try_handle(scope, receive, send):
                    return True
                return await message_http.try_handle(scope, receive, send)

            changes.handle = handle

            async def http_application(scope, receive, send):
                if scope["type"] == "http" and scope.get("path", "").startswith("/v1/") and scope.get("path") != "/v1/changes":
                    path = scope["path"]
                    reads[path] = reads.get(path, 0) + 1
                if scope["type"] != "http" or scope.get("path", "").startswith("/mcp"):
                    await mcp.application(scope, receive, send)
                    return

                async def cors(message):
                    if message["type"] == "http.response.start":
                        request_origin = dict(scope.get("headers", ())).get(b"origin")
                        if request_origin:
                            message = {**message, "headers": [*message.get("headers", []),
                                (b"access-control-allow-origin", request_origin),
                                (b"access-control-allow-credentials", b"true")]}
                    await send(message)

                if not await handle(scope, receive, cors):
                    await send_json(cors, 404, {"error": "not_found"})

            async def application(scope, receive, send):
                if scope["type"] != "http" or scope.get("path") != "/v1/changes":
                    return await http_application(scope, receive, send)
                streams["active"] += 1
                streams["total"] += 1
                streams["peak"] = max(streams["peak"], streams["active"])
                try:
                    await http_application(scope, receive, send)
                finally:
                    streams["active"] -= 1

            server = uvicorn.Server(uvicorn.Config(application, log_level="error", lifespan="on",
                                                   timeout_graceful_shutdown=3))
            startup = server.startup

            async def ready(*args, **kwargs):
                await startup(*args, **kwargs)
                print("OC_STREAM_FIXTURE " + json.dumps({
                    "origin": origin, "session": session, "hand": token, "device": device,
                }), flush=True)

            server.startup = ready
            async def stop_from_parent():
                await asyncio.to_thread(sys.stdin.readline)
                publisher.close()
                server.should_exit = True

            stop = asyncio.create_task(stop_from_parent())
            try:
                await server.serve(sockets=[listener])
            finally:
                publisher.close()
                stop.cancel()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=0)
    asyncio.run(run(parser.parse_args().port))
