#!/usr/bin/env python3
"""The OC context gate.

Criterion: is the current directory an OC project (does it have an anchor)? No
anchor is hard silence. If it is, does the board have any live card, unless
broadcast mode is on, which activates on anchor alone. Exit 0 means activate, exit
1 means silence.

Used by four hooks as a gate: once gate-B fails, a hook exits immediately, staying
as quiet as native CC in a non-OC or already-drained directory. Because
session-start gates on this too, an empty queue going fully silent is a natural
consequence, needing no extra logic.

Opt-in and anchor-driven, never falling back to git-remote or basename — that
eliminates false activation from a name collision. Queries the OC App read-only,
free and with no LLM, under a short timeout so an unreachable OC App never slows
startup. TTL-cached by slug, so most startups return from one file read. Tests can
inject a fixture to skip the real query.
"""
import json
import os
import sys
import time
import urllib.request

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)
sys.path.insert(0, os.path.normpath(os.path.join(_HERE, "..", "..", "policy")))
from oc_project import oc_slug, oc_dir  # noqa: E402  the anchor-driven criterion, shared with squad_gate

LIVE = {"todo", "ready", "running", "blocked"}


def _app_url():
    if os.environ.get("OC_APP_BASE_URL"):
        return os.environ["OC_APP_BASE_URL"].rstrip("/") + "/mcp"
    try:
        cfg = json.load(open(os.path.expanduser("~/.claude.json"), encoding="utf-8"))
        return cfg.get("mcpServers", {}).get("oc-app", {}).get("url", "")
    except Exception:
        return ""


def _mcp_board_summary(url, slug, timeout):
    """Read all bound WorkItem-board summaries for an anchored project."""
    def post(payload, sid=None):
        hdr = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if sid:
            hdr["mcp-session-id"] = sid
        req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=hdr, method="POST")
        r = urllib.request.urlopen(req, timeout=timeout)
        sid2 = r.headers.get("mcp-session-id")
        ctype = (r.headers.get("Content-Type") or "").lower()
        msg = None
        if "text/event-stream" in ctype:
            for ln in r:
                ln = ln.decode("utf-8", "replace").strip()
                if ln.startswith("data:"):
                    c = ln[5:].strip()
                    if c and c != "[DONE]":
                        try:
                            msg = json.loads(c)
                            break
                        except Exception:
                            pass
        else:
            try:
                msg = json.loads(r.read().decode("utf-8", "replace"))
            except Exception:
                msg = None
        r.close()
        return sid2, msg
    try:
        sid, _ = post({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                       "params": {"protocolVersion": "2024-11-05", "capabilities": {},
                                  "clientInfo": {"name": "oc-gate", "version": "1"}}})
        try:
            post({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}}, sid)
        except Exception:
            pass
        _, m = post({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                     "params": {"name": "work-execution/project-board-summary", "arguments": {"project": slug}}}, sid)
    except Exception:
        return None
    if not m or "result" not in m:
        return None
    txt = "".join(c.get("text", "") for c in m["result"].get("content", []) if c.get("type") == "text")
    try:
        return json.loads(txt)
    except Exception:
        return None


def _live_count(slug, timeout):
    fx = os.environ.get("OC_GATE_FIXTURE")
    if fx:
        try:
            data = json.load(open(fx, encoding="utf-8"))
        except Exception:
            return None
    else:
        url = _app_url()
        if not url:
            return None
        data = _mcp_board_summary(url, slug, timeout)
        if data is None:
            return None
    cards = data.get("cards", []) if isinstance(data, dict) else []
    return sum(1 for c in cards if c.get("status") in LIVE)


def main():
    if os.environ.get("OC_SESSION") == "1":
        return 0
    # opt-in means the anchor exists. No anchor means not an OC project: hard
    # silence, no slug heuristics, no OC App query, no injection — eliminating both
    # false activation from name collisions and OC App round-trips for non-OC
    # directories.
    slug = oc_slug()
    if not slug:
        return 1
    # broadcast mode: activate on anchor alone, without checking the board
    if os.environ.get("OC_GATE_ANY_PROJECT") == "1":
        return 0
    # default mode: anchor plus a live card on the board activates; an empty
    # queue or unreachable board stays silent
    ttl = int(os.environ.get("OC_GATE_TTL", "60"))
    timeout = float(os.environ.get("OC_GATE_TIMEOUT", "3"))
    now = int(time.time())
    _ocd = oc_dir(slug)                                       # the per-project cache lives at <repo>/.oc/
    cache = os.path.join(_ocd, "gate.json") if _ocd else None  # no matching anchor means no cache
    if not os.environ.get("OC_GATE_FIXTURE"):
        try:
            c = json.load(open(cache, encoding="utf-8"))
            if now - int(c.get("ts", 0)) < ttl:  # a cache entry means the board was reachable last time
                return 0 if int(c.get("live", 0)) > 0 else 1
        except Exception:
            pass
    live = _live_count(slug, timeout)
    if live is None:
        return 1  # an unreachable OC App or missing board stays silent, never blocking plain CC
    try:
        json.dump({"ts": now, "live": live}, open(cache, "w", encoding="utf-8"))
    except Exception:
        pass
    return 0 if live > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
