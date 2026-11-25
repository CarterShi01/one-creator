"""Every Agent Client Protocol (ACP) v1 message shape hosting sends or reads.

ACP v1 (agentclientprotocol.com) is JSON-RPC 2.0 over the Agent's stdio, one
JSON object per line (spec page "Overview" / "Transports": newline-delimited,
UTF-8, no embedded newlines). Hosting is the *client*; the Agent subprocess is
the *agent*.

All names below are written from the v1 spec pages named in each comment.
They have NOT been checked against the official ``schema.json`` or a real
Agent from this machine (no network, no Agents here). Step 0 verifies them;
when it finds a difference, change it here and nowhere else.
"""

from __future__ import annotations

PROTOCOL_VERSION = 1  # "Initialization": an integer major version; v1 is stable.

# ------------------------------------------------------------ JSON-RPC errors
# "Overview" / JSON-RPC 2.0: standard codes.
PARSE_ERROR = -32700
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
# "Authentication": a gated request fails with ``auth_required``; the v1 schema
# gives it code -32000. Step 0: confirm the code and that it is returned by
# ``session/new`` (not only by ``session/prompt``).
AUTH_REQUIRED = -32000

# -------------------------------------------------------- methods (client → agent)
INITIALIZE = "initialize"              # "Initialization"
AUTHENTICATE = "authenticate"          # "Authentication" (never called by hosting)
SESSION_NEW = "session/new"            # "Session Setup"
SESSION_LOAD = "session/load"          # "Session Setup" › Loading Sessions
SESSION_PROMPT = "session/prompt"      # "Prompt Turn"
SESSION_CANCEL = "session/cancel"      # "Prompt Turn" › Cancellation (a notification)
SESSION_SET_MODE = "session/set_mode"  # "Session Modes"

# -------------------------------------------------------- methods (agent → client)
SESSION_UPDATE = "session/update"                          # notification, "Prompt Turn"
SESSION_REQUEST_PERMISSION = "session/request_permission"  # request, "Tool Calls" › Requesting Permission
# Hosting declares no file system and no terminal, so an Agent must not send
# ``fs/read_text_file``, ``fs/write_text_file`` or ``terminal/*``; if it does,
# the answer is METHOD_NOT_FOUND.

# ------------------------------------------------------------- stop reasons
# "Prompt Turn" › Stop Reasons. Anything else is treated like end_turn.
STOP_REASONS = ("end_turn", "max_tokens", "max_turn_requests", "refusal", "cancelled")

# --------------------------------------------------------- tool call kinds
# "Tool Calls" › Tool Kind.
TOOL_KINDS = ("read", "edit", "delete", "move", "search", "execute", "think", "fetch",
              "switch_mode", "other")

# ------------------------------------------------------ permission options
# "Tool Calls" › Requesting Permission › PermissionOptionKind.
OPTION_KINDS = ("allow_once", "allow_always", "reject_once", "reject_always")
#: OC's three answers (what a person picks in OC) → the option kinds that may
#: carry them, in preference order. "allow_always" lasts for the one session.
CHOICE_KINDS = {
    "allow_once": ("allow_once",),
    "allow_always": ("allow_always", "allow_once"),
    "reject": ("reject_once", "reject_always"),
}


def initialize_params(version: str) -> dict:
    """"Initialization": declare v1 and offer no client file system or terminal.

    Without ``fs`` and ``terminal`` the Agent uses its own tools to read, write
    and run commands in ``cwd``.
    """

    return {
        "protocolVersion": PROTOCOL_VERSION,
        "clientCapabilities": {
            "fs": {"readTextFile": False, "writeTextFile": False},
            "terminal": False,
        },
        "clientInfo": {"name": "oc-hosting", "title": "OC", "version": version},
    }


def agent_facts(result: dict) -> dict:
    """What hosting keeps from the ``initialize`` result.

    "Initialization" › Agent Capabilities: ``loadSession`` (bool) and
    ``mcpCapabilities.http`` (bool) / ``.sse``; ``authMethods`` from
    "Authentication"; ``agentInfo`` (name, version) is optional.
    """

    capabilities = result.get("agentCapabilities") if isinstance(result, dict) else None
    capabilities = capabilities if isinstance(capabilities, dict) else {}
    mcp = capabilities.get("mcpCapabilities") if isinstance(capabilities.get("mcpCapabilities"), dict) else {}
    info = result.get("agentInfo") if isinstance(result.get("agentInfo"), dict) else {}
    methods = result.get("authMethods") if isinstance(result.get("authMethods"), list) else []
    return {
        "protocol_version": result.get("protocolVersion"),
        "load_session": capabilities.get("loadSession") is True,
        "mcp_http": mcp.get("http") is True,
        "auth_methods": [
            {"id": str(row.get("id") or ""), "name": str(row.get("name") or "")[:80],
             "type": str(row.get("type") or "agent")}
            for row in methods if isinstance(row, dict)
        ][:8],
        "name": str(info.get("name") or "")[:80],
        "version": str(info.get("version") or "")[:40],
    }


def http_mcp_server(url: str, token: str) -> dict:
    """"Session Setup" › MCP Servers › HTTP: headers are a list of name/value pairs.

    Step 0: confirm each Agent sends the header on every request.
    """

    return {"type": "http", "name": "oc", "url": url,
            "headers": [{"name": "Authorization", "value": "Bearer " + token}]}


def stdio_mcp_server(command: list[str], env: dict[str, str]) -> dict:
    """"Session Setup" › MCP Servers › Stdio: ``command`` and ``args`` apart, env as pairs."""

    return {"name": "oc", "command": command[0], "args": command[1:],
            "env": [{"name": key, "value": value} for key, value in env.items()]}


def session_new_params(cwd: str, servers: list[dict]) -> dict:
    return {"cwd": cwd, "mcpServers": servers}


def session_load_params(session_id: str, cwd: str, servers: list[dict]) -> dict:
    """"Session Setup" › Loading Sessions: the Agent replays history as ``session/update``."""

    return {"sessionId": session_id, "cwd": cwd, "mcpServers": servers}


def prompt_params(session_id: str, text: str) -> dict:
    """"Prompt Turn": a prompt is a list of content blocks; text is always supported."""

    return {"sessionId": session_id, "prompt": [{"type": "text", "text": text}]}


def cancel_params(session_id: str) -> dict:
    return {"sessionId": session_id}


def update_summary(params: dict) -> str:
    """One short activity line from a ``session/update``; no content is kept.

    "Prompt Turn" › ``update.sessionUpdate`` is one of ``agent_message_chunk``,
    ``agent_thought_chunk``, ``user_message_chunk``, ``tool_call``,
    ``tool_call_update``, ``plan``, ``available_commands_update``,
    ``current_mode_update``. Tool calls carry ``toolCallId``, ``title``,
    ``kind`` and ``status``.
    """

    update = params.get("update") if isinstance(params, dict) else None
    if not isinstance(update, dict):
        return ""
    kind = str(update.get("sessionUpdate") or "")[:40]
    if kind in {"tool_call", "tool_call_update"}:
        parts = [kind, str(update.get("kind") or ""), str(update.get("status") or ""),
                 str(update.get("title") or "")[:120], str(update.get("toolCallId") or "")[:60]]
        return " ".join(part for part in parts if part)
    return kind


def permission_request(request_id: object, params: dict) -> dict:
    """The pending question as hosting reports it: ``{id, title, kind, locations, options}``.

    "Tool Calls" › Requesting Permission: params ``sessionId``, ``toolCall``
    (a tool-call update: ``toolCallId``, ``title``, ``kind``, ``locations``
    [{path, line}]) and ``options`` [{``optionId``, ``name``, ``kind``}].
    """

    call = params.get("toolCall") if isinstance(params.get("toolCall"), dict) else {}
    options = []
    for row in params.get("options") or ():
        if isinstance(row, dict) and row.get("optionId") is not None:
            options.append({"id": str(row["optionId"]), "label": str(row.get("name") or "")[:80],
                            "kind": str(row.get("kind") or "")})
    locations = [str(row.get("path")) for row in call.get("locations") or ()
                 if isinstance(row, dict) and row.get("path")]
    return {
        "id": str(request_id),
        "title": str(call.get("title") or call.get("kind") or "tool")[:300],
        "kind": str(call.get("kind") or "other") if call.get("kind") in TOOL_KINDS else "other",
        "locations": locations[:20],
        "options": options[:8],
    }


def permission_selected(option_id: str) -> dict:
    """"Tool Calls" › Requesting Permission: the response carries an outcome."""

    return {"outcome": {"outcome": "selected", "optionId": option_id}}


def permission_cancelled() -> dict:
    """"Prompt Turn" › Cancellation: pending permission requests are answered ``cancelled``."""

    return {"outcome": {"outcome": "cancelled"}}


def option_for(options: list[dict], choice: str) -> str | None:
    """The Agent's option id for OC's answer; ``None`` when nothing safe matches.

    An answer OC does not know means reject.
    """

    for kind in CHOICE_KINDS.get(choice, CHOICE_KINDS["reject"]):
        for option in options:
            if option.get("kind") == kind:
                return option["id"]
    return None


__all__ = [name for name in dir() if not name.startswith("_")]


#: How Agents name a tool of the MCP server hosting attaches as ``oc``. Calls to
#: OC itself are the Task's own work channel and OC checks each one, so they
#: are never put to the person. Claude Code names them ``mcp__oc__<tool>``
#: (seen 2026-11-24 with claude-agent-acp 0.23.1); other Agents: step 0.
OC_TOOL_TITLE_PREFIXES = ("mcp__oc__",)


def is_oc_tool(request: dict) -> bool:
    title = str(request.get("title") or "")
    return title.startswith(OC_TOOL_TITLE_PREFIXES)


#: The mode in which an Agent asks before acting. Some Agents start a session in
#: a mode that approves actions by itself (claude-agent-acp 0.110 starts in
#: Claude's ``auto``); hosting switches to this one when the person wants to be
#: asked, so its own confirmation levels decide. Seen 2026-11-25.
ASKING_MODE_ID = "default"


def asking_mode(created: dict) -> str | None:
    """The mode to switch a new session to, or None when it already asks or has no such mode."""

    modes = created.get("modes") if isinstance(created, dict) else None
    if not isinstance(modes, dict):
        return None
    available = {str(row.get("id")) for row in modes.get("availableModes") or () if isinstance(row, dict)}
    if ASKING_MODE_ID in available and modes.get("currentModeId") != ASKING_MODE_ID:
        return ASKING_MODE_ID
    return None


def set_mode_params(session_id: str, mode_id: str) -> dict:
    return {"sessionId": session_id, "modeId": mode_id}
