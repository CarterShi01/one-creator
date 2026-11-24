"""Public, credential-free instructions for connecting an Agent to this OC.

``/api/setup`` is the one source of the connect instructions: the Workspace
Agent page, the desktop client and the browser setup page only render it.
"""
from __future__ import annotations

import os
import re
import shlex
from urllib.parse import urlsplit

from hands.adapters.directory import hosting_agents, public_directory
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


def hosting_agent_rows() -> list[tuple[str, str]]:
    """Agents a hosting computer can start, from the Agent directory."""

    return [(row["id"], row["name"]) for row in hosting_agents()]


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
        "clients": [
            {"id": row["id"], "label": row["name"], "connection_name": "oc",
             "add_command": (row["connect"]["lines"] or [""])[0],
             "login_command": (row["connect"]["lines"][1:] or [""])[0],
             "lines": row["connect"]["lines"], "then": row["connect"]["then"]}
            for row in public_directory(endpoint) if row["connect"]
        ],
        # The sentence a person gives any other Agent that speaks MCP.
        "instruction": (
            f"请把你自己接入我的 OC：把 {endpoint} 添加为名为 oc 的 MCP 服务（streamable-http），"
            "然后发起它的 MCP 登录，我会在浏览器里同意一次，并在同意页选好你是哪个 Agent。"
            f"不要向我要密码或 token；做不到的步骤如实告诉我。完整说明在 {origin}/setup 。"
        ),
        # Any other Agent that speaks MCP OAuth: add the endpoint as a
        # streamable-http server and start its own sign-in.
        "generic": ("Add the endpoint as a streamable-http MCP server named oc and start the "
                    "Agent's own MCP sign-in. An unauthenticated request answers 401 with "
                    "WWW-Authenticate; OAuth metadata is at /.well-known/oauth-authorization-server."),
        # No "after_connect" step: the person picks the Agent's kind and role on
        # the consent page.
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
            "Start the Agent's MCP sign-in. The person allows it once in the browser and "
            "picks, on that page, which Agent this is and whether it works or keeps watch "
            "as their router; nothing is copied by hand.",
        ],
        # A worker never schedules itself for OC. The router is the one exception:
        # see ``router``.
        "not_needed": ["OC Client", "a local OC", "a separate hosting product", "a bearer token",
                       "a scheduled task or hook (for a worker Agent)"],
    }


def router_section() -> dict:
    """What an Agent that keeps watch as the person's router does in addition."""

    return {
        "schema": "oc.router-setup/1",
        "role": "automation/router",
        "first": "check-in",
        "every_seconds": 300,
        "recurring": ("Create a recurring job on your own side that runs every 5 minutes: "
                      "check in through automation/router and clear its inbox. OC never calls "
                      "the router with content; items it has not seen after 10 minutes go to "
                      "the person."),
        "agents": [{"id": row["id"], "label": row["name"],
                    "recipe": (row["resident"] or {}).get("schedule_recipe", "")}
                   for row in public_directory("{endpoint}") if row["resident"]],
    }


def hosting_section(origin: str, official_origin: str | None = None) -> dict:
    """How hosting reaches a computer without a desktop.

    On a desktop, hosting is part of the OC application and needs no install.
    A server without a desktop installs the same hosting component with one
    command from the official site, never from this OC. ``install_command``
    carries the literal ``{token}``: a one-time code a signed-in person gets
    from ``registration_path``.
    """
    official = (official_origin if official_origin is not None
                else os.environ.get("OC_OFFICIAL_HOME_ORIGIN", "")).strip().rstrip("/")
    try:
        official = setup_origin(official) if official else ""
    except ValueError:
        official = ""
    install_url = f"{official}/hosting/install.sh" if official else None
    return {
        "schema": "oc.hosting-setup/1",
        "label": "托管",
        "meaning": ("Hosting runs on the computer where your Code Agents are signed in: it takes "
                    "hosted Tasks from this OC, starts those Agents over the Agent Client "
                    "Protocol and keeps them working until the Task is accepted. On a desktop "
                    "it is part of the OC application."),
        "install_url": install_url,
        "install_command": (f"curl -fsSL {shlex.quote(install_url)} | sh -s -- --oc "
                            f"{shlex.quote(origin)} --token {{token}}") if install_url else None,
        "registration_path": "/v1/account/hosting/registrations",
        "connect_command": f"oc-hosting connect {shlex.quote(origin)}",
        "project_command": "oc-hosting project add <project> <folder>",
        "requirements": ["Linux x86_64 or arm64 for a computer without a desktop",
                         "At least one supported Code Agent installed and signed in on that machine"],
        "agents": [{"id": agent, "label": label} for agent, label in hosting_agent_rows()],
        "agent": "hosting",
        "wake": "hosted",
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
        "schema_version": "oc.agent-setup/4", "product": "ContextOctopus", "oc_origin": origin,
        "setup_url": origin + "/setup", "contract_url": origin + "/api/setup",
        "connect": connect_section(origin),
        "direct_mcp": direct_mcp_section(origin),
        "dispatch": dispatch_contract(),
        "hosting": hosting_section(origin),
        "router": router_section(),
        "directory": public_directory(origin + "/mcp"),
        "agents": [{"name": row["id"], "label": row["name"], "mcp": "supported"}
                   for row in public_directory(origin + "/mcp")],
        "consent": {"mcp": {"required": True, "scope": "Configure this Agent's scoped OC MCP access"}},
        "limitations": ["MCP access and browser identity are separate permissions.",
                        "OC's server does not install, launch, wake or control any Agent; an Agent takes work when its person tells it to.",
                        "Taking work without a person is hosting: the OC application on the Agent's computer starts it."],
    }
