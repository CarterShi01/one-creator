"""Public, credential-free instructions for connecting an Agent to this OC.

``/api/setup`` is the one source of the connect instructions: the Workspace
Agent page, the desktop client and the browser setup page only render it.
"""
from __future__ import annotations

import os
import re
import shlex
from urllib.parse import urlsplit

from hands.adapters.entrypoints import dispatch_contract


def setup_origin(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"https?://[^/?#\s\\]+/?", value):
        raise ValueError("invalid_setup_origin")
    url = urlsplit(value)
    if (url.username or url.password or not url.hostname
            or (url.scheme != "https" and url.hostname not in {"localhost", "127.0.0.1", "::1"})):
        raise ValueError("invalid_setup_origin")
    _ = url.port
    return value.rstrip("/")


#: Agent kinds OC knows by name, with their display labels.
_AGENTS = (("claude", "Claude Code"), ("codex", "Codex"), ("pi", "Pi"),
           ("copilot", "GitHub Copilot"), ("mcp", "Generic MCP"))


#: Agents OC Autopilot can drive through its local Omnigent (native CLIs), and
#: GitHub Copilot through its SDK once the person enables it on that machine.
AUTOPILOT_AGENTS = (
    ("claude", "Claude Code"), ("codex", "Codex"), ("cursor", "Cursor"), ("opencode", "OpenCode"),
    ("qwen", "Qwen Code"), ("kimi", "Kimi"), ("kiro", "Kiro"), ("goose", "Goose"),
    ("antigravity", "Antigravity"), ("pi", "Pi"), ("copilot", "GitHub Copilot"),
)


#: The Tool an Agent calls once after connecting so the person sees it by name.
REGISTER_TOOL = "work/claim/register-agent"


def direct_mcp_section(origin: str) -> dict:
    """Credential-free instructions for clients that speak MCP OAuth natively.

    This is the way an Agent connects: one MCP endpoint and one browser
    consent.  It needs no OC Client, no local OC and no control channel, and it
    does not depend on any release being published.  Commands contain no
    admission code or long-lived credential.
    """

    endpoint = origin + "/mcp"
    return {
        "schema": "oc.direct-mcp-setup/1",
        "preferred": True,
        "endpoint": endpoint,
        "transport": "streamable-http",
        "authorization": "oauth-authorization-code-pkce",
        "browser_confirmation": True,
        # ``lines`` are what a person runs in a terminal and ``then`` is what they
        # do next, in the words every OC page shows (06-F7 / 08-A2).
        "clients": [{
            "id": "claude", "label": "Claude Code", "connection_name": "oc",
            "add_command": f"claude mcp add --transport http oc {endpoint}",
            "login_command": "/mcp",
            "completion": (
                "Run /mcp inside Claude Code, choose oc and authenticate in the browser; "
                "a new Claude Code session can then read one OC object"
            ),
            "lines": [f"claude mcp add --transport http oc {endpoint}"],
            "then": "然后在 Claude Code 里输入 /mcp，选择 oc，在浏览器里同意一次。",
        }, {
            "id": "codex", "label": "Codex", "connection_name": "oc",
            "add_command": f"codex mcp add oc --url {endpoint}",
            "login_command": "codex mcp login oc",
            "completion": (
                "codex mcp list reports OAuth and a new Codex session can read one OC object"
            ),
            "lines": [f"codex mcp add oc --url {endpoint}", "codex mcp login oc"],
            "then": "第二行会打开浏览器，在里面同意一次。",
        }],
        # The sentence a person gives any other Agent that speaks MCP.
        "instruction": (
            f"请把你自己接入我的 OC：把 {endpoint} 添加为名为 oc 的 MCP 服务（streamable-http），"
            "然后发起它的 MCP 登录，我会在浏览器里同意一次。"
            f"连接成功后调用一次 {REGISTER_TOOL} 登记你自己。"
            f"不要向我要密码或 token；做不到的步骤如实告诉我。完整说明在 {origin}/setup 。"
        ),
        # Any other Agent that speaks MCP OAuth: add the endpoint as a
        # streamable-http server and start its own sign-in.
        "generic": ("Add the endpoint as a streamable-http MCP server named oc and start the "
                    "Agent's own MCP sign-in. An unauthenticated request answers 401 with "
                    "WWW-Authenticate; OAuth metadata is at /.well-known/oauth-authorization-server."),
        "after_connect": {
            "tool": REGISTER_TOOL,
            "instruction": (
                "Call register-agent once with your agent id (for example claude or codex) and "
                "the Projects you serve. The person sees this Agent as connected as soon as "
                "they allow it; registering adds its kind and its Projects."
            ),
        },
    }


def connect_section(origin: str) -> dict:
    """The whole of connecting an Agent, in the order to do it."""

    endpoint = origin + "/mcp"
    return {
        "schema": "oc.agent-connect/1",
        "preferred": "direct_mcp",
        "summary": ("Connecting an Agent is one MCP endpoint and one browser consent. No OC "
                    "Client, local OC or control channel is involved."),
        "steps": [
            f"Add {endpoint} to this Agent as a streamable-http MCP server named oc "
            "(direct_mcp.clients has the exact command for known Agents).",
            "Start the Agent's MCP sign-in. The person allows it once in the browser; "
            "nothing is copied by hand.",
            f"Call {REGISTER_TOOL} once so the person sees this Agent by kind.",
        ],
        "not_needed": ["OC Client", "a local OC", "OC Autopilot", "a bearer token",
                       "a scheduled task or hook"],
    }


def autopilot_section(origin: str, official_origin: str | None = None) -> dict:
    """How a developer installs OC Autopilot on a machine where their Code Agents run.

    OC Autopilot is a separate product (ADR 0155), needed only to automate
    Agents; connecting an Agent over MCP never needs it.  It is downloaded
    from the official site, never from this OC.  ``install_command`` carries
    the literal ``{token}``: a one-time code a signed-in person gets from
    ``registration_path``.
    """
    official = (official_origin if official_origin is not None
                else os.environ.get("OC_OFFICIAL_HOME_ORIGIN", "")).strip().rstrip("/")
    try:
        official = setup_origin(official) if official else ""
    except ValueError:
        official = ""
    install_url = f"{official}/autopilot/install.sh" if official else None
    return {
        "schema": "oc.autopilot-setup/1",
        "product": "OC Autopilot",
        "label": "OC 自动驾驶",
        "meaning": ("Only for automating Agents: runs on the machine where your Code Agents are "
                    "signed in, takes Autopilot Tasks from this OC and keeps the Agent working "
                    "until the Task is accepted."),
        "install_url": install_url,
        "install_command": (f"curl -fsSL {shlex.quote(install_url)} | sh -s -- --oc "
                            f"{shlex.quote(origin)} --token {{token}}") if install_url else None,
        "registration_path": "/v1/account/autopilot/registrations",
        "connect_command": f"oc-autopilot connect {shlex.quote(origin)}",
        "project_command": "oc-autopilot project add <project> <folder>",
        "requirements": ["Linux x86_64 or arm64",
                         "At least one supported Code Agent installed and signed in on that machine"],
        "agents": [{"id": agent, "label": label} for agent, label in AUTOPILOT_AGENTS],
        "agent": "autopilot",
        "wake": "resident",
    }


def setup_contract(origin: str) -> dict:
    """What an Agent reads to connect itself to this OC and start taking work.

    OC never installs, launches or hosts an Agent. Connecting is one MCP
    endpoint and one browser consent; the ``dispatch`` section names the Tools
    an Agent uses when its person tells it to take work. The optional
    command-line Client's software, platforms, enroll commands and device
    authorization were declared not needed and are no longer advertised.
    """
    origin = setup_origin(origin)
    return {
        "schema_version": "oc.agent-setup/3", "product": "ContextOctopus", "oc_origin": origin,
        "setup_url": origin + "/setup", "contract_url": origin + "/api/setup",
        "connect": connect_section(origin),
        "direct_mcp": direct_mcp_section(origin),
        "dispatch": dispatch_contract(),
        "autopilot": autopilot_section(origin),
        "agents": [{"name": name, "label": label, "mcp": "supported"} for name, label in _AGENTS],
        "consent": {"mcp": {"required": True, "scope": "Configure this Agent's scoped OC MCP access"}},
        "limitations": ["MCP access and browser identity are separate permissions.",
                        "OC does not install, launch, wake or control any Agent; an Agent takes work when its person tells it to.",
                        "Taking work without a person is OC Autopilot, a separate product on the Agent's machine."],
    }
