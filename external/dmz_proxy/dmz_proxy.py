#!/usr/bin/env python3
"""External sanitizing DMZ proxy for the core zone.

One container hosts N tools. Each pulls runtime data from the exposed zone,
sanitizes it structurally, and exposes it to the core brain over MCP. Adding a
tool means adding one `@mcp.tool()` plus a SCHEMA allowlist below — never
another container.

This proxy is not the primary defence, only the attack-surface reduction layer
in the middle of the stack. What actually contains a compromise of the exposed
zone sits at both ends: one-way network isolation, so the exposed zone can never
dial back into the core, and downstream human-in-the-loop, so pulled data can
only propose and never self-execute.

Three jobs here:
  1. Extract and sanitize, never pass through: per-tool field allowlists, strip
     control characters, collapse whitespace, truncate. This stops malformed
     payloads. It does NOT stop semantic injection — a malicious instruction can
     hide inside a legitimate title field and pass the allowlist — which is why
     the human gate downstream is required.
  2. Harden outbound, because the exposed zone's responses are fully untrusted:
     never follow redirects (a 30x could pivot SSRF into core-internal or cloud
     metadata addresses), pin the host, require https, cap the response size,
     and set a socket timeout.
  3. Stay one-way: only GET outward, never any inbound port back into the core.

Real keys come from environment variables and never enter git.
"""
import json
import os
import re
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from mcp.server.fastmcp import FastMCP

HOST = os.environ.get("DMZ_PROXY_HOST", "0.0.0.0")
PORT = int(os.environ.get("DMZ_PROXY_PORT", "8100"))
MAX_BYTES = int(os.environ.get("DMZ_MAX_BYTES", "1000000"))   # cap the response so a huge one cannot OOM us
TIMEOUT = int(os.environ.get("DMZ_TIMEOUT", "20"))

mcp = FastMCP("oc-dmz-proxy", host=HOST, port=PORT)

_CTRL = re.compile(r"[\x00-\x1f\x7f]")       # control characters are a common injection carrier


# ── Outbound hardening: no redirects, pinned host, https only, size cap ─────
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse to follow redirects: a compromised endpoint answering 30x must not make
    us fetch a core-internal address on its behalf."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, f"重定向已拒绝 → {newurl}", headers, fp)


_opener = urllib.request.build_opener(_NoRedirect)


def _pull(url: str, key: str) -> dict:
    """Pull one JSON document from a fixed https URL in the exposed zone, hardened."""
    parts = urlsplit(url)
    if parts.scheme != "https":
        raise ValueError(f"只允许 https,收到 {parts.scheme!r}")
    expect_host = parts.hostname               # pinned: config changes cannot redirect us
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {key}"})
    with _opener.open(req, timeout=TIMEOUT) as r:
        if urlsplit(r.geturl()).hostname != expect_host:   # belt and braces: final host unchanged
            raise ValueError("响应 host 与预期不符")
        data = r.read(MAX_BYTES + 1)            # one byte over the cap proves it is too large
    if len(data) > MAX_BYTES:
        raise ValueError(f"响应过大(> {MAX_BYTES} bytes),已拒绝")
    return json.loads(data.decode("utf-8"))


# ── Sanitizing primitives, shared by every tool ─────────────────────────────
def _clean(s: object, n: int = 280) -> str:
    """Stringify, strip control characters, collapse whitespace, truncate. The first
    layer against prompt injection: it reduces surface, it does not immunize."""
    txt = _CTRL.sub(" ", str(s if s is not None else ""))
    return re.sub(r"\s+", " ", txt).strip()[:n]


def _num(x: object) -> float:
    try:
        return round(float(x), 2)
    except (TypeError, ValueError):
        return 0.0


def _sanitize_rows(items: object, fields: dict, limit: int) -> list:
    """Allowlist-extract and sanitize rows. fields maps name to ('text', maxlen) or
    ('num', _). Rows that are not dicts are dropped."""
    rows = []
    for i, t in enumerate((items or [])[:limit], start=1):
        if not isinstance(t, dict):
            continue
        row = {"rank": i}
        for name, (kind, n) in fields.items():
            row[name] = _num(t.get(name)) if kind == "num" else _clean(t.get(name), n)
        rows.append(row)
    return rows


# ═══════════════════════════════════════════════════════════════════════════════
# Tools. Adding one means copying a block: endpoint constant, SCHEMA, and an
# @mcp.tool function. Never another container.
# ═══════════════════════════════════════════════════════════════════════════════

# ── Tool 1: idea-factory's daily top 3 ──
TOP3_URL = os.environ["TOP3_URL"]            # https://idea.enjoyapier.cloud/api/top3
TOP3_KEY = os.environ["TOP3_KEY"]            # matches IDEA_TOP3_API_KEY in the exposed zone
TOP3_FIELDS = {
    "title": ("text", 120),
    "one_liner": ("text", 280),
    "score": ("num", 0),
    "riskiest_assumption": ("text", 280),
    "cheap_experiment": ("text", 280),
}


@mcp.tool()
def idea_factory_top3() -> dict:
    """Today's top 3 curated ideas from idea-factory, sanitized and structured.

    Returns {date, count, top3:[{rank, title, one_liner, score,
    riskiest_assumption, cheap_experiment}]}. The proxy allowlists fields and
    sanitizes text; it adds no judgement of its own.
    """
    raw = _pull(TOP3_URL, TOP3_KEY)
    top3 = _sanitize_rows(raw.get("top3"), TOP3_FIELDS, limit=3)
    return {"date": _clean(raw.get("date"), 20), "count": len(top3), "top3": top3}


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
