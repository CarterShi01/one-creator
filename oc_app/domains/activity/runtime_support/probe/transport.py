"""How the probe reaches the Contexture application, and what it does when it cannot.

The MCP client is **not written twice**. `runner/oc_runner/mcp_client.py` already
speaks the small slice of the protocol a machine-side component needs
(initialize → tools/call over HTTP), and a second copy would be one more place
for a protocol change to be half-applied. The packaging step vendors that single
file next to this one; in a checkout it is imported from the repository instead.

Unreachable application endpoints are normal: laptops close, tunnels drop, tokens
expire. Failed reports go to a bounded outbox and ride along with the next
successful call. Nothing here ever raises into a caller — a hook that fails
loudly would make an observation able to break the work it is observing.
"""

import json
import os
import sys


OUTBOX_LIMIT_BYTES = 5 * 1024 * 1024
_TIMEOUT_SECONDS = 10


def home():
    """The probe's own state directory, alongside the Runner component's."""
    return os.path.expanduser(os.environ.get("OC_ACTIVITY_HOME") or "~/.oc/activity")


def outbox_path():
    return os.path.join(home(), "outbox.jsonl")


def _load_client_module():
    """Return the shared MCP client module, or None when it is not available.

    Two locations, in order: next to this file (how the installed component ships
    it) and the repository copy (how a checkout runs it). No third fallback and
    no inline reimplementation — if neither exists, the probe reports that it
            cannot reach the application rather than inventing a second transport.
    """
    here = os.path.dirname(os.path.abspath(__file__))
    candidates = [here, os.path.join(os.path.dirname(os.path.dirname(here)),
                                     "runner", "oc_runner")]
    for directory in candidates:
        if os.path.isfile(os.path.join(directory, "mcp_client.py")):
            if directory not in sys.path:
                sys.path.insert(0, directory)
            try:
                import mcp_client
                return mcp_client
            except Exception:               # noqa: BLE001 -- treated as unreachable
                return None
    return None


def endpoint():
    """The Contexture application endpoint this machine was installed against."""
    base = (os.environ.get("OC_APP_MCP_URL") or "").strip()
    if base:
        return base.rstrip("/")
    stamped = os.path.join(home(), "app-mcp-url")
    try:
        with open(stamped, encoding="utf-8") as stream:
            return stream.read().strip().rstrip("/")
    except OSError:
        return ""


def token():
    return (os.environ.get("OC_TOKEN") or "").strip()


def _append_outbox(calls):
    """Buffer failed reports, oldest dropped first once the file is too large."""
    path = outbox_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    lines = []
    try:
        with open(path, encoding="utf-8") as stream:
            lines = [line for line in stream.read().splitlines() if line.strip()]
    except OSError:
        lines = []
    lines.extend(json.dumps(call, ensure_ascii=False) for call in calls)
    blob = "\n".join(lines)
    while len(blob.encode("utf-8")) > OUTBOX_LIMIT_BYTES and len(lines) > 1:
        lines.pop(0)
        blob = "\n".join(lines)
    try:
        with open(path, "w", encoding="utf-8") as stream:
            stream.write(blob + "\n")
    except OSError:
        pass                                # a probe that cannot buffer still must not fail


def _drain_outbox(client):
    """Send buffered reports before the current one; drop what is accepted."""
    path = outbox_path()
    try:
        with open(path, encoding="utf-8") as stream:
            pending = [json.loads(line) for line in stream.read().splitlines() if line.strip()]
    except (OSError, ValueError):
        return 0
    sent = 0
    for call in pending:
        try:
            client.call(call["tool"], call.get("arguments") or {})
            sent += 1
        except Exception:                   # noqa: BLE001 -- still unreachable; keep the rest
            break
    remaining = pending[sent:]
    try:
        if remaining:
            with open(path, "w", encoding="utf-8") as stream:
                stream.write("\n".join(json.dumps(call, ensure_ascii=False)
                                       for call in remaining) + "\n")
        else:
            os.remove(path)
    except OSError:
        pass
    return sent


def report(tool, arguments):
    """Send one call, buffering it when Brain is unreachable.

    Returns a small result dict rather than raising: every caller of this module
    is either a session hook or a cron job, and neither has any use for an
    exception — the correct behaviour in both cases is to record and move on.
    """
    base, secret = endpoint(), token()
    if not base:
        _append_outbox([{"tool": tool, "arguments": arguments}])
        return {"ok": False, "error": "no-app-endpoint", "buffered": True}
    module = _load_client_module()
    if module is None:
        _append_outbox([{"tool": tool, "arguments": arguments}])
        return {"ok": False, "error": "no-transport", "buffered": True}
    client = module.McpClient(base, secret or None, timeout=_TIMEOUT_SECONDS,
                              client_name="oc-activity")
    drained = 0
    try:
        drained = _drain_outbox(client)
        result = client.call(tool, arguments)
    except Exception as error:              # noqa: BLE001 -- unreachable is the normal case
        _append_outbox([{"tool": tool, "arguments": arguments}])
        return {"ok": False, "error": "%s" % type(error).__name__, "buffered": True}
    return {"ok": True, "result": result, "drained": drained}


__all__ = ["OUTBOX_LIMIT_BYTES", "endpoint", "home", "outbox_path", "report", "token"]
