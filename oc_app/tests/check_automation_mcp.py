#!/usr/bin/env python3
"""The Automation Role over Contexture: messages for everyone, router Tools for the seat."""

import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from contexture import Principal
from contexture.core.model.system_api import SystemAPI
from contexture.server import TokenVerifier
from contexture.core.model.root_selection import SurfaceSelection
from contexture.server.application import compile_parts

from oc_app.bootstrap.authentication import ROUTER_SURFACE, RouterCeilingVerifier
from oc_app.capabilities.automation import AutomationRole
from oc_app.hosts.service.mcp import _principal_surface_ceiling
from oc_app.modules.automation.delivery.api import AgentNotificationEvent
from oc_app.modules.automation.router import (
    AutomationActor, AutomationApplication, SqlAutomationRepository,
)
from oc_app.modules.automation.inbox import (
    BoundMessageSink, MessageActor, MessageApplication, ObjectDbMessageRepository,
)
from oc_app.modules.automation.inbox.domain import is_external, module_of
from oc_app.platform.http.authentication import CredentialKindAuthenticator
from oc_app.tests.check_automation import Leases, Work


INBOX_TOOLS = tuple(f"automation/inbox/{name}" for name in (
    "list-messages", "get-message", "mark-message-read", "snooze-message", "acknowledge-message"))
ROUTER_TOOLS = ("check-in", "inbox", "decide", "open-work", "status", "relay-answer", "control",
                "recall", "definition", "schedules", "set-schedule", "start-schedule")


class Tokens(TokenVerifier):
    async def verify(self, token: str):
        kind, _, label = token.partition(":")
        if kind == "session":
            return Principal(subject="carter", claims={"credential_kind": "account_session"})
        return Principal(subject="carter", client_id=f"oc-hand-{label}",
                         scopes=frozenset({"oc:mcp"}),
                         claims={"credential_kind": "hand", "hand": label})


async def check() -> None:
    with TemporaryDirectory(prefix="oc-automation-mcp-") as directory:
        path = Path(directory) / "object.db"
        from oc_app.bootstrap.storage import storage_runtime
        storage_runtime(path).initialize()
        clock = lambda: "2026-11-13T10:00:00Z"
        messages = MessageApplication(
            ObjectDbMessageRepository(path), actor=lambda: MessageActor("carter"),
            clock=clock, principal_exists=lambda ref: ref == "principal://carter",
        )
        who = {"value": AutomationActor("carter")}
        repository = SqlAutomationRepository(path)
        automation = AutomationApplication(
            repository=repository, messages=messages, work=Work(), leases=Leases(),
            actor=lambda: who["value"], clock=clock, module_of=module_of, external=is_external,
        )
        message = BoundMessageSink(
            messages, "work.dispatch", lambda: "principal://carter",
        ).publish(
            source_event_key="blocked:l1", message_type="work.lease.blocked",
            summary="Task #3 的执行已阻塞", subject_refs=("work://task/3",),
            occurred_at="2026-11-13T10:00:00Z",
        )["message"]
        compiled = compile_parts(
            name="automation-test", roots=(AutomationRole,),
            channels=SimpleNamespace(message_api=messages, automation_api=automation),
        )
        api = SystemAPI(compiled.disclosure)
        discovered = await api.discover()
        assert [row["ref"] for row in discovered["roles"]] == ["automation"]
        opened = await api.open("automation")
        assert {row["ref"] for row in opened["roles"]} == {
            "automation/inbox", "automation/router", "automation/sources", "automation/reports",
        }
        assert {row["ref"] for row in opened["skills"]} == {
            "automation/review", "automation/personal-assistant",
        }
        assert not opened.get("tools")
        inbox = await api.open("automation/inbox")
        assert {row["ref"] for row in inbox["tools"]} == set(INBOX_TOOLS)
        serialized = json.dumps(inbox, sort_keys=True)
        assert not any(field in serialized for field in (
            "session_id", "run_id", "agent_ref", "handler_ref", "claimed_by",
        ))
        page = await api.invoke_read_only("automation/inbox/list-messages")
        assert page["messages"][0]["message"]["message_id"] == message["message_id"]
        changed = await api.invoke("automation/inbox/mark-message-read", {
            "message_ref": message["ref"], "expected_revision": 0,
            "idempotency_key": "mcp-read",
        })
        assert changed["effective_disposition"] == "read"

        # The router's ceiling is three exact paths: the same Tools and Skill it saw
        # when it was the whole `automation` root, and none of sources/reports.
        surface = SurfaceSelection.only(ROUTER_SURFACE).resolve(compiled.index)
        reachable = {ref: node.kind for ref, node in compiled.index.walk() if surface.contains_ref(ref)}
        assert {ref for ref, kind in reachable.items() if kind == "tool"} == {
            *INBOX_TOOLS, *(f"automation/router/{name}" for name in ROUTER_TOOLS)}
        assert {ref for ref, kind in reachable.items() if kind == "skill"} == {"automation/review"}
        assert not surface.contains_ref("automation/sources/queue-delivery")
        assert not surface.contains_ref("automation/reports/manifest")
        assert not surface.contains_ref("automation/personal-assistant")
        # Every ref a wake payload names opens on this tree.
        reply = AgentNotificationEvent(
            notification_id="ntf_" + "0" * 32, event_type="work.lease.blocked",
            message_ref=message["ref"], priority="high", created_at="2026-11-13T10:00:00Z",
        ).public()["reply"]
        for ref in (reply["role"], reply["read_tool"], *reply["disposition_tools"],
                    reply["router_tool"]):
            assert (await api.open(ref))["ref"] == ref, ref
        # A token issued with the old root names still resolves (and `audit` is dropped).
        legacy = _principal_surface_ceiling(Principal(subject="carter", claims={
            "contexture_select": ["information", "resident/automations/runs", "audit"]}))
        assert legacy.resolve(compiled.index).names == frozenset({
            "automation/sources", "automation/reports/runs"})

        router = await api.open("automation/router")
        assert {row["ref"].rsplit("/", 1)[1] for row in router["tools"]} == set(ROUTER_TOOLS)
        # No router Tool edits a resource or claims a Task.
        assert not any(word in json.dumps(router["tools"]) for word in (
            "write-resource", "claim-task", "next-task", "update-task",
        ))
        # Before a person names this connection, every router Tool refuses it.
        who["value"] = AutomationActor("carter", client_id="oc-hand-muse", label="Muse",
                                       kind="agent")
        try:
            await api.invoke("automation/router/check-in")
        except Exception as error:
            assert "not the router" in str(error)
        else:
            raise AssertionError("an unnamed connection acted as the router")
        who["value"] = AutomationActor("carter")
        automation.set_seat("oc-hand-muse", label="Muse")
        who["value"] = AutomationActor("carter", client_id="oc-hand-muse", label="Muse",
                                       kind="agent")
        checked = await api.invoke("automation/router/check-in")
        assert checked["ok"] and checked["counts"]["router"] == 1
        box = await api.invoke_read_only("automation/router/inbox")
        assert box["items"][0]["message_ref"] == message["ref"]
        recorded = await api.invoke("automation/router/decide", {"decisions": [{
            "message_ref": message["ref"], "outcome": "relay", "type": "blocked",
            "note": "已告诉你 #3 卡住了",
        }]})
        assert recorded["recorded"] == 1
        definition = await api.invoke_read_only("automation/router/definition")
        assert definition["autonomy"] == "relay" and definition["types"]

        # The seat is a server record: only the named connection gets the ceiling,
        # and a ceiling-bound credential cannot use the general HTTP routes.
        verifier = RouterCeilingVerifier(
            Tokens(), lambda subject, client: repository.seat_for_client(
                f"principal://{subject}", client) is not None,
        )
        muse = await verifier.verify("hand:muse")
        assert muse.claims["contexture_select"] == list(ROUTER_SURFACE)
        assert muse.subject == "carter" and "oc:mcp" in muse.scopes
        assert "contexture_select" not in (await verifier.verify("hand:claude")).claims
        assert "contexture_select" not in (await verifier.verify("session:x")).claims

        async def bearer(_request):
            return muse
        assert await CredentialKindAuthenticator(bearer, denied=frozenset())(None) is None
    print("Automation MCP checks: PASS")


if __name__ == "__main__":
    asyncio.run(check())
