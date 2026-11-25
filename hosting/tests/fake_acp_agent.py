#!/usr/bin/env python3
"""A scripted ACP v1 Agent on stdio, standard library only, for the engine tests.

Behaviour is chosen with environment variables:

``FAKE_ACP_MODE``
    ``normal``     every prompt sends two updates and ends with ``end_turn``;
    ``permission`` the first prompt asks ``session/request_permission`` and
                   ends after the answer (the chosen option id is echoed in an update);
    ``parallel``   the first prompt asks two permissions at once (two tools in
                   parallel) and ends only after both are answered;
    ``auth``       ``session/new`` and ``session/load`` fail with ``auth_required``;
    ``exit``       the process exits in the middle of the first prompt;
    ``hang``       prompts never end (until ``session/cancel``).
``FAKE_ACP_LOAD``  ``1`` advertises ``loadSession``; ``session/load`` replays one update.
``FAKE_ACP_HTTP``  ``0`` says it does not accept HTTP MCP servers.
``FAKE_ACP_MODES`` ``1`` starts sessions in ``auto`` and offers ``default``.
``FAKE_ACP_LOG``   a file that receives every message the client sent (JSON lines).
``FAKE_ACP_VERSION`` the protocol version it answers with (default 1).
"""

from __future__ import annotations

import json
import os
import sys
import threading

MODE = os.environ.get("FAKE_ACP_MODE", "normal")
LOG = os.environ.get("FAKE_ACP_LOG")
_lock = threading.Lock()
_ids = iter(range(1000, 10**6))
_waiting: dict[int, dict] = {}
_cancelled = threading.Event()


def send(message: dict) -> None:
    with _lock:
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
        sys.stdout.flush()


def log(message: dict) -> None:
    if LOG:
        with open(LOG, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(message) + "\n")


def update(session: str, body: dict) -> None:
    send({"method": "session/update", "params": {"sessionId": session, "update": body}})


def prompt(request_id, params: dict, first: list) -> None:
    session = params["sessionId"]
    update(session, {"sessionUpdate": "agent_message_chunk",
                     "content": {"type": "text", "text": "working"}})
    if MODE == "exit" and first[0]:
        os._exit(3)
    if MODE == "hang":
        _cancelled.wait()
        send({"id": request_id, "result": {"stopReason": "cancelled"}})
        return
    if MODE == "permission" and first[0]:
        first[0] = False
        asked = next(_ids)
        done = threading.Event()
        _waiting[asked] = {"done": done}
        send({"id": asked, "method": "session/request_permission", "params": {
            "sessionId": session,
            "toolCall": {"toolCallId": "call-1", "title": "Run npm install", "kind": "execute",
                         "locations": [{"path": os.getcwd()}]},
            "options": [
                {"optionId": "yes", "name": "Allow", "kind": "allow_once"},
                {"optionId": "always", "name": "Always", "kind": "allow_always"},
                {"optionId": "no", "name": "Reject", "kind": "reject_once"},
            ]}})
        done.wait()
        outcome = (_waiting.pop(asked).get("result") or {}).get("outcome") or {}
        update(session, {"sessionUpdate": "tool_call_update", "toolCallId": "call-1",
                         "status": "completed", "title": f"answered {outcome.get('optionId') or outcome.get('outcome')}"})
        send({"id": request_id, "result": {"stopReason": "cancelled" if outcome.get("outcome") == "cancelled" else "end_turn"}})
        return
    if MODE == "parallel" and first[0]:
        first[0] = False
        asked = []
        for title in ("Write a.txt", "Write b.txt"):
            number = next(_ids)
            _waiting[number] = {"done": threading.Event()}
            asked.append(number)
            send({"id": number, "method": "session/request_permission", "params": {
                "sessionId": session,
                "toolCall": {"toolCallId": f"call-{number}", "title": title, "kind": "edit",
                             "locations": [{"path": os.path.join(os.getcwd(), title[6:])}]},
                "options": [{"optionId": "yes", "name": "Allow", "kind": "allow_once"},
                            {"optionId": "no", "name": "Reject", "kind": "reject_once"}]}})
        for number in asked:
            _waiting[number]["done"].wait()
            _waiting.pop(number)
        send({"id": request_id, "result": {"stopReason": "end_turn"}})
        return
    first[0] = False
    update(session, {"sessionUpdate": "tool_call", "toolCallId": "call-2", "title": "Read file",
                     "kind": "read", "status": "completed"})
    send({"id": request_id, "result": {"stopReason": "end_turn"}})


def main() -> int:
    first = [True]
    sessions = 0
    for raw in sys.stdin:
        raw = raw.strip()
        if not raw:
            continue
        message = json.loads(raw)
        log(message)
        method, request_id, params = message.get("method"), message.get("id"), message.get("params") or {}
        if method is None:
            entry = _waiting.get(request_id)
            if entry is not None:
                entry["result"] = message.get("result")
                entry["done"].set()
            continue
        if method == "initialize":
            send({"id": request_id, "result": {
                "protocolVersion": int(os.environ.get("FAKE_ACP_VERSION", "1")),
                "agentCapabilities": {"loadSession": os.environ.get("FAKE_ACP_LOAD") == "1",
                                      "mcpCapabilities": {"http": os.environ.get("FAKE_ACP_HTTP", "1") == "1",
                                                          "sse": False}},
                "authMethods": [{"id": "login", "name": "Log in"}],
                "agentInfo": {"name": "fake-agent", "version": "0.0.1"}}})
        elif method in {"session/new", "session/load"}:
            if MODE == "auth":
                send({"id": request_id, "error": {"code": -32000, "message": "Authentication required"}})
                continue
            if method == "session/load":
                update(params["sessionId"], {"sessionUpdate": "user_message_chunk",
                                             "content": {"type": "text", "text": "earlier"}})
                send({"id": request_id, "result": None})
            else:
                sessions += 1
                result = {"sessionId": f"fake-{os.getpid()}-{sessions}"}
                if os.environ.get("FAKE_ACP_MODES") == "1":
                    # Starts in a mode that approves by itself, like claude-agent-acp 0.110.
                    result["modes"] = {"currentModeId": "auto", "availableModes": [
                        {"id": "auto", "name": "Auto"}, {"id": "default", "name": "Default"}]}
                send({"id": request_id, "result": result})
        elif method == "session/set_mode":
            send({"id": request_id, "result": {}})
        elif method == "session/prompt":
            threading.Thread(target=prompt, args=(request_id, params, first), daemon=True).start()
        elif method == "session/cancel":
            _cancelled.set()
            for entry in list(_waiting.values()):
                entry.setdefault("result", {"outcome": {"outcome": "cancelled"}})
                entry["done"].set()
        elif request_id is not None:
            send({"id": request_id, "error": {"code": -32601, "message": "not found"}})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
