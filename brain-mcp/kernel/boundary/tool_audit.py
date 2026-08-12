"""brain-mcp · gate/tool_audit -- tracks "who called which tool, and
when."

## This fills a real gap in the audit surface, not just test scaffolding

The existing audit layer (`kernel/boundary/audit.py`) records the
HTTP-layer `path`, but **every MCP call's path is always `/mcp`**. So
that audit trail can answer "which hand hit me, and when," but never
"what did it call." The project's audit design lists this as one of
the things that must still be preserved, but the current granularity
can't actually support that claim.

It's also a prerequisite for journey-level end-to-end tests: the
consistency of a whole operation depends on **the precision of every
individual call**, and today "which tools this journey actually
called, in what order" is completely unobservable. What can't be
observed can't be tested, and what can't be tested ends up relying on
prompt discipline instead -- and **discipline written into a prompt
can be skipped; discipline written into an assertion cannot.**

## Three rules

1. **Never raises.** Same as the existing audit layer: a logging
   failure must never block the real call. Auditing is a side channel.
2. **Never records arguments.** Only the tool name and the outcome are
   recorded. Arguments can contain card text, pending-item answers,
   memory content -- recording them would effectively open a second
   place where sensitive data comes to rest, which is exactly what the
   project's data containment rules are meant to prevent.
3. **Off by default.** Only enabled with `OC_TOOL_AUDIT=1`. Production
   shouldn't pay a standing disk-write cost for a testing feature;
   turning it on is an explicit action taken during debugging or
   verification.

## Why this is wrapped at registration time, not in middleware

Middleware sits at the HTTP layer and can't see the tool name (that
requires parsing the JSON-RPC body, and middleware doesn't currently
buffer the body -- changing that would touch a real request-handling
path). Registration time has exactly one attachment point (`server.py`'s
`mcp`), so wrapping there covers every intent tool **with zero
intrusion into any tool's own implementation**.
"""
import functools
import inspect
import json
import os
import time

try:
    import storage_port
except ImportError:  # pragma: no cover - standalone legacy use.
    storage_port = None


def enabled():
    return os.environ.get("OC_TOOL_AUDIT") == "1"


def log_path():
    """Tool audit log under the Storage audit ledger."""
    override = os.environ.get("OC_TOOL_AUDIT_LOG")
    if override:
        return override
    if storage_port is not None and storage_port.configured():
        return os.path.join(storage_port.container("ledger.audit"), "tool-calls.jsonl")
    raise RuntimeError(
        "Storage port is not configured; set OC_TOOL_AUDIT_LOG only for an isolated test")


def _who():
    """The current principal. When it can't be resolved, this is `(unset)` -- **it never falls back to any specific identity**."""
    try:
        import principal_ctx as PC
        return PC.current_or(None) or "(未声明)"
    except Exception:  # noqa: BLE001
        return "(未声明)"


def record(tool, ok, ms, error=None):
    """Appends one entry. **Never raises.**"""
    if not enabled():
        return None
    try:
        row = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "tool": str(tool)[:64],
            "principal": str(_who())[:64],
            "hand": str(os.environ.get("OC_HAND_LABEL") or "(未声明)")[:64],
            "ok": bool(ok),
            "ms": int(ms),
        }
        if error:
            # keeps only the **exception type name**, never the message -- the message could carry card text or a path.
            row["error"] = str(error)[:64]
        path = log_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        return row
    except Exception:  # noqa: BLE001 -- auditing is a side channel, any failure here is swallowed
        return None


def instrument(mcp):
    """Wraps `mcp.tool()` so every registered intent gets recorded.

    Uses `functools.wraps`: `inspect.signature` follows `__wrapped__`,
      so FastMCP's schema generation (signature plus type annotations)
      stays **completely unchanged**. This has to be pinned by a
      selftest -- a wrapper that silently alters a tool's signature
      shows up as "some parameter vanished on the wire," which is one
      of the hardest bug classes to track down.

    Handles both sync and async: most intent bodies are `async def`,
    but some, like `team_surface`, are plain `def`.
    """
    original = mcp.tool

    def tool(*t_args, **t_kwargs):
        decorate = original(*t_args, **t_kwargs)

        def wrap(fn):
            name = fn.__name__
            if inspect.iscoroutinefunction(fn):
                @functools.wraps(fn)
                async def timed(*a, **kw):
                    start = time.time()
                    try:
                        out = await fn(*a, **kw)
                    except Exception as error:  # noqa: BLE001 -- records it, then re-raises unchanged
                        record(name, False, (time.time() - start) * 1000,
                               type(error).__name__)
                        raise
                    record(name, True, (time.time() - start) * 1000)
                    return out
            else:
                @functools.wraps(fn)
                def timed(*a, **kw):
                    start = time.time()
                    try:
                        out = fn(*a, **kw)
                    except Exception as error:  # noqa: BLE001
                        record(name, False, (time.time() - start) * 1000,
                               type(error).__name__)
                        raise
                    record(name, True, (time.time() - start) * 1000)
                    return out
            return decorate(timed)
        return wrap

    mcp.tool = tool
    return mcp


def read(path=None, limit=500):
    """Reads back the call sequence (for journey assertions). File doesn't exist -> `[]`."""
    target = path or log_path()
    if not os.path.isfile(target):
        return []
    rows = []
    with open(target, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue          # skip a half-written line, so one bad row doesn't ruin the whole read
    return rows[-limit:]


__all__ = ["enabled", "log_path", "record", "instrument", "read"]
