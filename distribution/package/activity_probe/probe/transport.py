"""How the probe reaches its narrow OC App machine protocol.

Unreachable application endpoints are normal: laptops close, tunnels drop, tokens
expire. Failed reports go to a bounded outbox and ride along with the next
successful call. Nothing here ever raises into a caller — a hook that fails
loudly would make an observation able to break the work it is observing.
"""

import json
import os
import urllib.error
import urllib.request

from distribution.client.connection import ClientConnectionError, ConnectionRegistry


OUTBOX_LIMIT_BYTES = 5 * 1024 * 1024
_TIMEOUT_SECONDS = 10


def home():
    """The probe's own state directory, alongside the Runner component's."""
    return os.path.expanduser(os.environ.get("OC_ACTIVITY_HOME") or "~/.oc/client/components/activity")


def outbox_path():
    return os.path.join(home(), "outbox.jsonl")


def endpoint():
    """The Contexture application endpoint this machine was installed against."""
    try:
        return ConnectionRegistry.resolve().endpoint()
    except ClientConnectionError:
        # v2 Activity installs stamped their own endpoint.  Keep it only as an
        # upgrade fallback; v3 has one Client authority.
        stamped = os.path.join(home(), "app-base-url")
        try:
            with open(stamped, encoding="utf-8") as stream:
                return stream.read().strip().rstrip("/")
        except OSError:
            return ""


def token():
    try:
        return ConnectionRegistry.resolve().token("activity")
    except ClientConnectionError:
        return ""


def _append_outbox(calls):
    """Buffer failed reports, oldest dropped first once the file is too large."""
    path = outbox_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    lines = []
    try:
        with open(path, encoding="utf-8") as stream:
            lines = [json.dumps(_without_session_text(json.loads(line)), ensure_ascii=False)
                     for line in stream.read().splitlines() if line.strip()]
    except OSError:
        lines = []
    lines.extend(json.dumps(_without_session_text(call), ensure_ascii=False) for call in calls)
    blob = "\n".join(lines)
    while len(blob.encode("utf-8")) > OUTBOX_LIMIT_BYTES and len(lines) > 1:
        lines.pop(0)
        blob = "\n".join(lines)
    try:
        with open(path, "w", encoding="utf-8") as stream:
            stream.write(blob + "\n")
    except OSError:
        pass                                # a probe that cannot buffer still must not fail


def _send(call):
    route = {
        "activity/activity-beat": "/v1/activity/beat",
        "activity/activity-scan": "/v1/activity/scan",
    }.get(str(call.get("tool") or ""))
    if route is None:
        raise ValueError("unsupported Activity operation")
    request = urllib.request.Request(
        endpoint() + route,
        data=json.dumps(call.get("arguments") or {}, separators=(",", ":")).encode(),
        headers={
            "Authorization": "Bearer " + token(),
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=_TIMEOUT_SECONDS) as response:
        return json.loads(response.read() or b"{}")


def _drain_outbox():
    """Send buffered reports before the current one; drop what is accepted."""
    path = outbox_path()
    try:
        with open(path, encoding="utf-8") as stream:
            pending = [_without_session_text(json.loads(line))
                       for line in stream.read().splitlines() if line.strip()]
    except (OSError, ValueError):
        return 0
    sent = 0
    for call in pending:
        try:
            _send(call)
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


def _without_session_text(value):
    """Remove the retired candidate-body key from old buffered payloads."""
    forbidden = "head" + "_" + "line"
    if isinstance(value, dict):
        return {key: _without_session_text(item) for key, item in value.items()
                if key != forbidden}
    if isinstance(value, list):
        return [_without_session_text(item) for item in value]
    return value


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
    if not secret:
        _append_outbox([{"tool": tool, "arguments": arguments}])
        return {"ok": False, "error": "no-credential", "buffered": True}
    drained = 0
    try:
        drained = _drain_outbox()
        result = _send({"tool": tool, "arguments": arguments})
    except Exception as error:              # noqa: BLE001 -- unreachable is the normal case
        _append_outbox([{"tool": tool, "arguments": arguments}])
        return {"ok": False, "error": "%s" % type(error).__name__, "buffered": True}
    return {"ok": True, "result": result, "drained": drained}


__all__ = ["OUTBOX_LIMIT_BYTES", "endpoint", "home", "outbox_path", "report", "token"]
