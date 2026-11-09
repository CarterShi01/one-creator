"""Public, credential-free enrollment instructions over prebuilt Client releases."""
from __future__ import annotations

import io
import json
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

def provider_address(value: str) -> str:
    if not isinstance(value, str) or re.search(r"[\s\\\x00-\x1f\x7f]", value):
        raise ValueError("invalid_provider_address")
    url = urlsplit(value)
    setup_origin(f"{url.scheme}://{url.netloc}")
    if url.query or url.fragment or ".." in url.path.split("/"):
        raise ValueError("invalid_provider_address")
    return value.rstrip("/")


def setup_contract(origin: str, provider_url: str, catalog: ReleaseCatalog | None) -> dict:
    origin = setup_origin(origin)
    provider = None
    if provider_url:
        try:
            provider = provider_address(provider_url)
        except ValueError:
            provider = None
    software = {"state": "unavailable", "source": "selected_oc",
                "verification": "signed_or_pinned_release", "version": None,
                "reason": "The Agent-led Client release has not been published for this OC."}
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
                software["reason"] = "The published Client predates Agent-led enrollment. Rebuild and publish the Client bundle."
        except ReleaseNotFound:
            pass
        except (ReleaseCorrupt, tarfile.TarError, KeyError, json.JSONDecodeError):
            software["reason"] = "The published Client release could not be verified. Repair publication before enrollment."
    platforms = []
    for platform in ("linux", "macos", "windows"):
        entrance = origin + ("/oc.ps1" if platform == "windows" else "/oc")
        bootstrap = f"irm '{entrance}' | iex" if platform == "windows" else f"curl -fsSL {shlex.quote(entrance)} | bash -s -- enroll --agent mcp --mcp-only"
        enrollment = '& "$HOME\\.oc\\bin\\oc.cmd" enroll --agent mcp --mcp-only' if platform == "windows" else '"$HOME/.local/bin/oc" enroll --agent mcp --mcp-only'
        platforms.append({
            "platform": platform, "entrance_url": entrance, "readme_url": origin + "/setup",
            "bootstrap_command": bootstrap if software["state"] == "available" else None,
            "enrollment_command": enrollment if software["state"] == "available" else None,
            "requirements": (["Windows PowerShell and WSL with Python 3.12+", "Managed Agent execution uses its supported WSL or explicit native bridge"]
                             if platform == "windows" else ["Python 3.12+ and Node.js 22+", "Managed execution needs uv and supported Agent authorization",
                                                           "Persistent Host uses systemd user" if platform == "linux" else "Persistent Host uses launchd"]),
        })
    return {
        "schema_version": "oc.agent-setup/1", "product": "ContextOctopus", "oc_origin": origin,
        "setup_url": origin + "/setup", "contract_url": origin + "/api/setup", "software": software,
        "provider": {"state": "available" if provider else "unavailable", "server_url": provider},
        "platforms": platforms,
        "capability_tiers": capability_tiers(),
        "entry_targets": public_entry_catalog(),
        "dispatch": dispatch_contract(),
        "agents": [
            {"name": name, "label": label, "mcp": "supported", "managed_entry": entry,
             "native_daily_sessions": "unsupported", "capability_tier": "managed" if entry else "connected",
             "wake": agent_wake(name)}
            for name, label, entry in (("claude", "Claude Code", "oc agent claude"),
                                       ("codex", "Codex", "oc agent codex"),
                                       ("pi", "Pi", "oc agent pi"), ("copilot", "GitHub Copilot", "oc agent copilot"),
                                       ("mcp", "Generic MCP", None))
        ],
        "consent": {"mcp": {"required": True, "scope": "Configure this Agent's scoped OC MCP access"},
                    "host": {"required": True, "optional": True,
                             "scope": "Install/enable supported background execution only after explicit confirmation"}},
        "authorization": {"authority": "selected_oc", "request_path": "/v1/account/device-authorizations",
                          "exchange_path": "/v1/account/device-authorizations/exchange", "browser_path": "/link",
                          "continuation": "one_time_code_to_requesting_agent"},
        "limitations": ["MCP access, browser identity and Host execution are separate permissions.",
                        "Use enroll --managed --confirmed only after reviewing background execution scope.",
                        "A registered Host does not adopt arbitrary existing or original IDE Sessions.",
                        "Software comes from this OC's verified release catalog; official mirrors may be configured by its operator."],
    }
