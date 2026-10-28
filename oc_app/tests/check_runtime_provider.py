"""Contract checks for the thin Omnigent inventory/create adapter."""

from __future__ import annotations

import json
from urllib.error import URLError

from hands.control.application import HandsActor, HandsApplication
from hands.control.domain import RuntimeCreateIntent, RuntimeSessionQuery
from hands.providers.omnigent import OmnigentHandsProvider

NOW = "2026-08-29T12:00:00Z"


class FakeTransport:
    def __init__(self, routes: dict[str, object]) -> None:
        self.routes = routes
        self.calls = []

    def __call__(self, method, url, headers, timeout):
        self.calls.append((method, url, headers, timeout))
        path = "/" + url.split("/", 3)[3]
        value = self.routes.get(path.split("?", 1)[0])
        if isinstance(value, Exception):
            raise value
        if value is None:
            return 404, b"{}"
        return 200, json.dumps(value).encode()


class FakeControlTransport:
    def __init__(self) -> None:
        self.calls = []

    def __call__(self, method, url, headers, timeout, body):
        self.calls.append((method, url, headers, timeout, body))
        if url.endswith("/events"):
            return 200, b'{"queued": true, "item_id": "event-1"}'
        if url.endswith("/resolve"):
            return 200, b'{"queued": true, "item_id": "elicitation-1"}'
        changes = json.loads(body or b"{}") if method == "PATCH" else {}
        archived = bool(changes.get("archived"))
        collaboration_mode = changes.get("collaboration_mode")
        return 201, json.dumps({
            "id": "session-created", "agent_id": "agent-1", "agent_name": "Worker",
            "harness": "codex-native", "host_id": "host-1", "status": "running",
            "archived": archived, "created_at": 1, "updated_at": 1,
            **({"collaboration_mode": collaboration_mode} if collaboration_mode else {}),
            "workspace": "/private", "items": [{"content": "private"}],
        }).encode()


def provider(transport, control=None):
    return OmnigentHandsProvider(
        "https://runtime.example.test", "secret-token", transport=transport,
        control_transport=control, clock=lambda: NOW,
    )


def check() -> None:
    transport = FakeTransport({
        "/health": {"status": "ok"},
        "/v1/hosts": {"hosts": [{
            "host_id": "host-1", "name": "core", "status": "online",
            "configured_harnesses": {"codex": True, "claude": "needs-auth"},
            "credential": "must-not-leak",
        }]},
        "/v1/harnesses": {"data": [{
            "id": "codex", "label": "Codex", "capabilities": {
                "integration_mode": "cli-subprocess", "interrupt": True,
            },
        }]},
        "/v1/sessions": {"data": [{
            "id": "session-1", "title": "work", "status": "running",
            "agent_id": "agent-1", "host_id": "host-1", "harness": "codex",
            "archived": False, "pending_elicitations_count": 2,
            "workspace": "/private", "items": [{"content": "private"}],
        }], "last_id": None, "has_more": False},
        "/v1/sessions/session-1": {
            "id": "session-1", "status": "idle", "agent_id": "agent-1",
            "harness": "codex", "archived": False,
            "pending_elicitations": [{
                "type": "response.elicitation_request",
                "elicitation_id": "elicit-1",
                "params": {
                    "message": "Codex needs input",
                    "content_preview": "shell({\"commands\":[{\"identifier\":\"git status --short\"}]})",
                    "ask_user_question": {"questions": [{
                        "id": "framework", "header": "Stack",
                        "question": "Pick a framework", "multiSelect": False,
                        "isOther": True, "isSecret": False,
                        "options": [
                            {"label": "React", "description": "Web UI"},
                            {"label": "Vue", "description": "Progressive UI"},
                        ],
                    }]},
                },
            }],
            "total_cost_usd": 0.25,
            "usage_by_model": {"model": {"input_tokens": 10, "output_tokens": 2,
                                             "total_tokens": 12}},
            "workspace": "/private", "items": [{"content": "private"}],
        },
        "/v1/sessions/session-1/items": {"data": [], "has_more": False},
    })
    adapter = provider(transport)
    capabilities = adapter.capabilities()
    assert capabilities.control == (
        "create", "message", "elicitation", "interrupt", "stop", "archive",
        "collaboration_mode",
    )
    host = adapter.list_hosts()[0]
    assert host.configured_harnesses == ("codex",)
    assert "must-not-leak" not in json.dumps(host.as_dict())
    assert adapter.list_harnesses()[0].ref == "codex"
    sessions, cursor = adapter.list_sessions(RuntimeSessionQuery(limit=20))
    assert cursor is None and sessions[0].pending_elicitations == 2
    assert "workspace" not in sessions[0].as_dict()
    assert len(sessions[0].workspace_fingerprint or "") == 64
    detail = adapter.get_session("session-1")
    assert detail.ref == "session-1"
    assert detail.pending_elicitation_refs == ("elicit-1",)
    assert "private" not in json.dumps(detail.as_dict())
    assert "include_items=false" in transport.calls[-1][1]
    usage = adapter.get_session_usage("session-1")
    assert usage.total_tokens == 12 and usage.total_cost_usd == 0.25
    items, cursor = adapter.get_session_items("session-1")
    assert cursor is None and items == []
    questions = adapter.get_pending_elicitations("session-1")
    assert questions[0].ref == "elicit-1" and questions[0].message == "Pick a framework"
    assert questions[0].choices == ("React", "Vue")
    assert questions[0].input_mode == "single_select"
    assert questions[0].content_preview == (
        'shell({"commands":[{"identifier":"git status --short"}]})'
    )
    assert questions[0].questions[0].as_dict() == {
        "id": "framework", "question": "Pick a framework", "header": "Stack",
        "choices": (
            {"label": "React", "description": "Web UI"},
            {"label": "Vue", "description": "Progressive UI"},
        ),
        "multi_select": False, "allows_other": True, "secret": False,
    }

    control = FakeControlTransport()
    creator = provider(FakeTransport({
        "/v1/sessions": {"data": [], "last_id": None, "has_more": False},
        "/v1/sessions/session-created/items": {"data": [], "has_more": False},
    }), control)
    digest = "a" * 64
    assert creator.find_session_by_intent(digest) is None
    created = creator.create_session(RuntimeCreateIntent(
        provider_agent_ref="agent-1", executor_kind="codex", title="Task",
        provider_host_ref="host-1", workspace="/workspace",
        initial_message="Return only OK",
    ), digest)
    assert created.ref == "session-created"
    assert len(control.calls) == 1
    create_body = json.loads(control.calls[0][4])
    assert create_body["agent_id"] == "agent-1"
    assert create_body["title"] == "Task"
    assert create_body["labels"] == {"oc.managed": "1", "oc.intent": digest}
    assert create_body["initial_items"] == [] and create_body["host_type"] == "external"
    assert creator.message_state(created.ref, digest) == "absent"
    assert creator.ensure_initial_message(
        created.ref, "Return only OK", digest,
    ) is True
    assert len(control.calls) == 2
    event_body = json.loads(control.calls[1][4])
    assert control.calls[1][1].endswith("/v1/sessions/session-created/events")
    assert event_body["data"]["content"][0]["text"] == "Return only OK"
    assert event_body["data"]["stable_id"] == digest[:32]
    assert "oc-delivery" not in json.dumps(event_body)

    untitled_control = FakeControlTransport()
    untitled = provider(FakeTransport({}), untitled_control)
    untitled.create_session(RuntimeCreateIntent(
        provider_agent_ref="agent-1", executor_kind="codex", title=None,
        provider_host_ref="host-1", workspace="/workspace",
    ), "b" * 64)
    untitled_body = json.loads(untitled_control.calls[0][4])
    assert "title" not in untitled_body

    pending = provider(FakeTransport({
        "/v1/sessions/session-created/items": {"data": [{
            "id": digest[:32], "type": "message", "role": "user",
            "content": [{"type": "input_text", "text": "Return only OK"}],
        }], "has_more": False},
    }), control)
    assert pending.message_state(created.ref, digest) == "pending"
    assert pending.ensure_message(created.ref, "Return only OK", digest) == "pending"
    responded = provider(FakeTransport({
        "/v1/sessions/session-created/items": {"data": [
            {"type": "message", "role": "assistant", "content": []},
            {"id": digest[:32], "type": "message", "role": "user", "content": [
                {"type": "input_text", "text": "Return only OK"},
            ]},
        ], "has_more": False},
    }), control)
    assert responded.message_state(created.ref, digest) == "responded"
    assert responded.ensure_message(created.ref, "Return only OK", digest) == "responded"
    failed = provider(FakeTransport({
        "/v1/sessions/session-created/items": {"data": [
            {"type": "error", "text": "harness turn timed out"},
            {"id": digest[:32], "type": "message", "role": "user", "content": []},
        ], "has_more": False},
    }), control)
    assert failed.message_state(created.ref, digest) == "failed"
    assert failed.ensure_message(created.ref, "Return only OK", digest) == "failed"
    recovered = provider(FakeTransport({
        "/v1/sessions/session-created/items": {"data": [
            {"type": "message", "role": "assistant", "content": []},
            {"type": "error", "text": "older transient failure"},
            {"id": digest[:32], "type": "message", "role": "user", "content": []},
        ], "has_more": False},
    }), control)
    assert recovered.message_state(created.ref, digest) == "responded"
    unmarked = provider(FakeTransport({
        "/v1/sessions/session-created/items": {"data": [
            {"type": "message", "role": "assistant", "content": []},
            {"id": "server-generated", "type": "message", "role": "user", "content": [
                {"type": "input_text", "text": "Return only OK"},
            ]},
        ], "has_more": False},
    }), control)
    assert unmarked.latest_turn_state(created.ref) == "responded"
    assert unmarked.ensure_message(
        created.ref, "Return only OK", digest, reconcile_unmarked=True,
    ) == "responded"
    assert len(control.calls) == 2, "unmarked recovery must not post a duplicate turn"
    archived = creator.set_session_archived(created.ref, True)
    assert archived.archived is True and control.calls[-1][0] == "PATCH"
    assert json.loads(control.calls[-1][4]) == {"archived": True}
    planned = creator.set_session_collaboration_mode(created.ref, "plan")
    assert planned.collaboration_mode == "plan" and control.calls[-1][0] == "PATCH"
    assert json.loads(control.calls[-1][4]) == {"collaboration_mode": "plan"}

    interactive = provider(FakeTransport({
        "/v1/sessions/session-created/items": {
            "data": [
                {"id": f"item-{index}", "type": "message", "role": "assistant",
                 "content": [{"type": "output_text", "text": "x" * 4096}]}
                for index in range(9)
            ],
            "has_more": False,
        },
        "/v1/sessions/session-created": {
            "id": "session-created", "status": "idle", "archived": False,
            "harness": "codex-native", "collaboration_mode": "default",
            "pending_elicitations": [{
                "elicitation_id": "elicit-1", "params": {"message": "Proceed?"},
            }],
        },
    }), control)
    assert interactive.send_session_message(
        "session-created", "Continue", delivery_key=digest,
    )["delivery_state"] == "posted"
    assert interactive.resolve_elicitation(
        "session-created", "elicit-1", action="accept", content={"approved": True},
    )["queued"] is True
    assert interactive.interrupt_session("session-created")["item_id"] == "event-1"
    assert interactive.stop_session("session-created")["item_id"] == "event-1"
    event_types = [json.loads(call[4]).get("type") for call in control.calls if call[1].endswith("/events")]
    assert event_types[-2:] == ["interrupt", "stop_session"]

    workbench = HandsApplication(
        interactive,
        actor=lambda: HandsActor("founder", founder=True,
                                 permissions=frozenset({"runtime.workbench"})),
        clock=lambda: NOW,
        session_access=lambda actor, session, action: actor.principal_id == "founder",
    )
    progress = workbench.session_progress("session-created")
    assert progress["schema_version"] == "oc.runtime-session-progress/1"
    assert sum(len((row.get("text") or "").encode()) for row in progress["items"]) <= 32 * 1024
    assert progress["text_truncated"] is True
    assert workbench.pending_elicitations("session-created")["elicitations"][0]["ref"] == "elicit-1"
    mode = workbench.set_session_collaboration_mode("session-created", "plan")
    assert mode["changed"] is True and mode["session"]["collaboration_mode"] == "plan"
    sent = workbench.send_session_message("session-created", "Continue", idempotency_key="message-1")
    assert sent["delivery_state"] == "posted"
    answered = workbench.answer_elicitation(
        "session-created", "elicit-1", action="accept", content={"approved": True},
    )
    assert answered["result"]["queued"] is True
    for invalid_action in ("approve", "", "ACCEPT_ALL"):
        try:
            workbench.answer_elicitation(
                "session-created", "elicit-1", action=invalid_action,
            )
        except ValueError:
            pass
        else:
            raise AssertionError("arbitrary elicitation action was accepted")
    try:
        workbench.answer_elicitation(
            "session-created", "elicit-1", action="accept",
            content={"answer": "x" * 16_384},
        )
    except ValueError:
        pass
    else:
        raise AssertionError("oversized elicitation content was accepted")

    down = HandsApplication(
        provider(FakeTransport({"/v1/hosts": URLError("down")})),
        actor=lambda: HandsActor(
            "founder", founder=True,
            permissions=frozenset({"runtime.infrastructure"}),
        ),
    ).hosts()
    assert down["availability"] == "unavailable"

    partner = HandsApplication(
        adapter, actor=lambda: HandsActor(
            "member", founder=False,
            permissions=frozenset({"runtime.infrastructure"}),
        ),
    )
    assert partner.capabilities()["provider"] == "omnigent"

    for invalid in (0, 201):
        try:
            RuntimeSessionQuery(limit=invalid)
        except ValueError:
            pass
        else:
            raise AssertionError("unbounded Session query was accepted")


def main() -> int:
    check()
    print("Omnigent provider: sanitized inventory, registered-Agent create and failures pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
