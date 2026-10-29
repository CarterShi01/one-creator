"""Render review-only ingress snippets for an existing user-owned server."""

from __future__ import annotations

import re
from typing import Any

INGRESS_PLAN_SCHEMA = "contextoctopus.existing-ingress-plan/1"
_HOSTNAME = re.compile(
    r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+"
    r"[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?",
)


def _hostname(value: str) -> str:
    normalized = value.strip().lower().rstrip(".")
    if normalized != value or not _HOSTNAME.fullmatch(normalized):
        raise ValueError("hostname must be a lowercase fully qualified DNS name")
    return normalized


def existing_ingress_plan(hostname: str) -> dict[str, Any]:
    """Return text for human review; never inspect or mutate the host edge."""
    host = _hostname(hostname)
    upstream = "127.0.0.1:8787"
    nginx = "\n".join((
        f"server_name {host};",
        "location / {",
        f"    proxy_pass http://{upstream};",
        "    proxy_http_version 1.1;",
        "    proxy_set_header Host $host;",
        "    proxy_set_header X-Forwarded-Host $host;",
        "    proxy_set_header X-Forwarded-Proto $scheme;",
        "    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;",
        "    proxy_set_header Upgrade $http_upgrade;",
        "    proxy_set_header Connection \"upgrade\";",
        "}",
    )) + "\n"
    caddy = "\n".join((
        f"{host} {{",
        f"    reverse_proxy {upstream}",
        "}",
    )) + "\n"
    return {
        "schema": INGRESS_PLAN_SCHEMA,
        "target": "existing-server",
        "hostname": host,
        "public_origin": f"https://{host}",
        "upstream": f"http://{upstream}",
        "upstream_scope": "loopback-only",
        "applies_changes": False,
        "reloads_existing_edge": False,
        "opens_firewall": False,
        "tls_owner": "user-existing-edge",
        "snippets": {"nginx-location": nginx, "caddy-site": caddy},
        "review": [
            "confirm DNS points to this server",
            "confirm the existing edge owns a valid TLS certificate",
            "merge one snippet into the user-owned edge configuration",
            "validate the edge configuration with its native check command",
            "reload the edge explicitly",
            "run ContextOctopus ready and Agent handoff checks over HTTPS",
        ],
    }
