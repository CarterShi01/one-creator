"""Public, credential-free enrollment instructions over prebuilt Client releases."""
from __future__ import annotations

import io
import json
import os
import re
import shlex
import tarfile
from pathlib import PurePosixPath
from urllib.parse import urlsplit

from hands.adapters.entrypoints import (
    agent_wake, capability_tiers, dispatch_contract, public_entry_catalog,
)

from .service import ReleaseCatalog, ReleaseCorrupt, ReleaseNotFound


def setup_origin(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"https?://[^/?#\s\\]+/?", value):
        raise ValueError("invalid_setup_origin")
    url = urlsplit(value)
    if (url.username or url.password or not url.hostname
            or (url.scheme != "https" and url.hostname not in {"localhost", "127.0.0.1", "::1"})):
        raise ValueError("invalid_setup_origin")
    _ = url.port
    return value.rstrip("/")


#: Agent kinds the enroll command accepts, with their display labels.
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
        "clients": [{
            "id": "claude", "label": "Claude Code", "connection_name": "oc",
            "add_command": f"claude mcp add --transport http oc {endpoint}",
            "login_command": "/mcp",
            "completion": (
                "Run /mcp inside Claude Code, choose oc and authenticate in the browser; "
                "a new Claude Code session can then read one OC object"
            ),
        }, {
            "id": "codex", "label": "Codex", "connection_name": "oc",
            "add_command": f"codex mcp add oc --url {endpoint}",
            "login_command": "codex mcp login oc",
            "completion": (
                "codex mcp list reports OAuth and a new Codex session can read one OC object"
            ),
        }],
        # Any other Agent that speaks MCP OAuth: add the endpoint as a
        # streamable-http server and start its own sign-in.
        "generic": ("Add the endpoint as a streamable-http MCP server named oc and start the "
                    "Agent's own MCP sign-in. An unauthenticated request answers 401 with "
                    "WWW-Authenticate; OAuth metadata is at /.well-known/oauth-authorization-server."),
        "after_connect": {
            "tool": REGISTER_TOOL,
            "instruction": (
                "Call register-agent once with your agent id (for example claude or codex) and "
                "how you learn of work (human when the person tells you). The person sees this "
                "Agent as connected as soon as they allow it; registering adds its kind, its "
                "wake level and the Projects it serves."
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
            f"Call {REGISTER_TOOL} once so the person sees this Agent by kind and wake level.",
        ],
        "not_needed": ["OC Client", "a local OC", "OC Autopilot", "a bearer token"],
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


def setup_contract(origin: str, catalog: ReleaseCatalog | None) -> dict:
    """What an Agent reads to connect itself to this OC and start taking work.

    OC never installs, launches or hosts an Agent. Enrollment only connects the
    Agent over MCP; the ``dispatch`` section says how it learns of work.
    """
    origin = setup_origin(origin)
    # The OC command-line Client is an optional extra for Agents that cannot
    # speak MCP OAuth themselves.  An OC that does not publish it is complete:
    # ``direct_mcp`` is the way to connect and nothing is missing.
    software = {"state": "not_offered", "optional": True, "source": "selected_oc",
                "verification": "signed_or_pinned_release", "version": None,
                "reason": ("This OC does not offer the optional OC command-line Client. "
                           "It is not needed: connect over direct_mcp.")}
    if catalog is not None:
        try:
            release = catalog.resolve("client")
            document = json.loads(release.manifest_bytes)
            version = document.get("version") if isinstance(document, dict) else None
            if not isinstance(version, str) or not version or len(version) > 80:
                raise ReleaseCorrupt("Client release version is invalid")
            with tarfile.open(fileobj=io.BytesIO(release.artifact_bytes()), mode="r:gz") as archive:
                names = []
                for index, item in enumerate(archive):
                    name = PurePosixPath(item.name)
                    if index >= 4096 or name.is_absolute() or ".." in name.parts or not (item.isfile() or item.isdir()):
                        raise ReleaseCorrupt("Client archive inventory is unsafe")
                    if item.isfile():
                        names.append(item.name)
            if any(name.endswith("/distribution/client/enrollment.py") or name == "distribution/client/enrollment.py" for name in names):
                software.update(state="available", version=version, reason=None)
            else:
                software.update(state="unavailable", reason=(
                    "The published optional Client predates Agent-led enrollment. "
                    "Connect over direct_mcp; the operator may rebuild and publish the Client bundle."))
        except ReleaseNotFound:
            pass
        except (ReleaseCorrupt, tarfile.TarError, KeyError, json.JSONDecodeError):
            software.update(state="unavailable", reason=(
                "The published optional Client release could not be verified. "
                "Connect over direct_mcp; the operator must repair publication before it is offered."))
    # Commands for the optional Client exist only when it can be installed;
    # an absent path is absent, never a row of nulls.
    platforms = []
    for platform in ("linux", "macos", "windows") if software["state"] == "available" else ():
        entrance = origin + ("/oc.ps1" if platform == "windows" else "/oc")
        bootstrap = f"irm '{entrance}' | iex" if platform == "windows" else f"curl -fsSL {shlex.quote(entrance)} | bash -s -- enroll --agent mcp"
        enrollment = '& "$HOME\\.oc\\bin\\oc.cmd" enroll --agent mcp' if platform == "windows" else '"$HOME/.local/bin/oc" enroll --agent mcp'
        platforms.append({
            "platform": platform, "entrance_url": entrance, "readme_url": origin + "/setup",
            "bootstrap_command": bootstrap, "enrollment_command": enrollment,
            "requirements": (["Windows PowerShell and WSL with Python 3.12+"]
                             if platform == "windows" else ["Python 3.12+"]),
        })
    return {
        "schema_version": "oc.agent-setup/2", "product": "ContextOctopus", "oc_origin": origin,
        "setup_url": origin + "/setup", "contract_url": origin + "/api/setup",
        "connect": connect_section(origin),
        "direct_mcp": direct_mcp_section(origin),
        "software": software,
        "platforms": platforms,
        "capability_tiers": capability_tiers(),
        "entry_targets": public_entry_catalog(),
        "dispatch": dispatch_contract(),
        "autopilot": autopilot_section(origin),
        "agents": [
            {"name": name, "label": label, "mcp": "supported",
             **({"enroll_command": f"oc enroll --agent {name}"}
                if software["state"] == "available" else {}),
             "wake": agent_wake(name)}
            for name, label in _AGENTS
        ],
        "consent": {"mcp": {"required": True, "scope": "Configure this Agent's scoped OC MCP access"}},
        "authorization": {"authority": "selected_oc", "request_path": "/v1/account/device-authorizations",
                          "exchange_path": "/v1/account/device-authorizations/exchange", "browser_path": "/link",
                          "continuation": "one_time_code_to_requesting_agent"},
        "limitations": ["MCP access and browser identity are separate permissions.",
                        "OC does not install, launch or control any Agent; the Agent asks OC for work.",
                        "Automations an Agent runs on its own schedule belong to that Agent; OC only records them.",
                        "Software comes from this OC's verified release catalog; official mirrors may be configured by its operator."],
    }
