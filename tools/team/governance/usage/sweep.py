#!/usr/bin/env python3
"""The single usage-collection entry point.

Collapses several once-independent scrapers into one command and one cron job.
Idempotent: each pull adapter tracks a last-seen cursor in side state, so running
twice in a row leaves the second delta empty. Fail-soft: one probe failing (an
unreachable gateway, a missing hermes-home) does not affect the others, and every
probe's result is returned for doctor/logs to see.

otel-ingest is not here: it is a push-type service the CC hooks call, and sweep
manages pull-type probes only. Roles are not here either: role usage is a
transaction whose authority is the board and is federated at read time, never
collected or written to this ledger.

Usage:
  python3 tools/team/governance/usage/sweep.py            # one pass over every pull probe
  python3 tools/team/governance/usage/sweep.py --selftest
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

_TEAM = HERE
while os.path.basename(_TEAM) != "team" and _TEAM != os.path.dirname(_TEAM):
    _TEAM = os.path.dirname(_TEAM)
if _TEAM not in sys.path:
    sys.path.insert(0, _TEAM)
_REPO = os.path.dirname(os.path.dirname(_TEAM))
if _REPO not in sys.path:
    sys.path.append(_REPO)
from storage import paths as oc_paths  # noqa: E402

# Each pull adapter probes a confluence point. Adding a hand means one import and
# one call here.
import gateway_scrape        # noqa: E402  the gateway confluence point (leaf-mcp prometheus)
import hermes_usage_scrape   # noqa: E402  the in-brain confluence point (skills/.usage.json)

# The probe registry: name → (call, whether a result counts as output). Add a hand or probe by adding an entry.
ADAPTERS = [
    ("gateway", lambda: gateway_scrape.scrape()),
    ("hermes",  lambda: hermes_usage_scrape.scrape()),
]


def sweep():
    """Run one pass over every pull probe. Returns {probe_name: result or
    {'__error__':...}}, fail-soft — one probe failing does not affect the others.

    This is not a read-only operation: each adapter advances its own last-seen
    cursor, so running it twice in a row leaves the second delta empty. It must
    only be called once by cron — anything calling it on a request path competes
    with the ledger for the same increment. The cockpit reads `read_state()`
    instead.
    """
    out = {}
    for name, fn in ADAPTERS:
        try:
            out[name] = fn()
        except Exception as e:  # noqa: BLE001  fail-soft: one probe failing does not stop the pass
            out[name] = {"__error__": f"{type(e).__name__}: {e}"}
    return out


# ── Persisting the collection results ───────────────────────────────────────
#
# The cockpit's usage source used to call `sweep()` directly on the HTTP request
# path, and sweep is not read-only — it advances cursors. That meant something
# claiming to be a read-only adapter was writing to disk, the panel showed a
# number that drifted with the polling period and had no stable meaning, and the
# panel competed with the accounting cron for the same increment: opening the
# panel could make the ledger under-count. This is a correctness problem, not a
# performance one.
#
# Now collection runs once from cron and writes the result here; the snapshot
# reads it instead (run once, use twice).
#
# The write path goes through `oc_paths.oc_ledger` to Storage. The production cron
# runs in the Brain container, which can both read provider probes and write
# Storage authority; the Hermes agent mounts only the provider subtree and cannot
# regain full OC root write access through a telemetry script.
STATE_NAME = "usage-sweep-state.json"


def state_path(ensure_dir=False):
    return oc_paths.oc_ledger(STATE_NAME, ensure_dir=ensure_dir)


def write_state(results):
    """Persist one collection pass. An atomic replace, so a reader never sees a partial JSON."""
    sp = state_path(ensure_dir=True)
    tmp = sp + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"at": time.time(), "results": results}, f, ensure_ascii=False)
    os.replace(tmp, sp)
    return sp


def read_state():
    """→ (results, at). Nothing persisted yet returns (None, 0.0); the caller decides how to express "none"."""
    sp = state_path()
    if not os.path.isfile(sp):
        return None, 0.0
    with open(sp, encoding="utf-8") as f:
        doc = json.load(f) or {}
    return (doc.get("results") or {}), float(doc.get("at") or 0)


def _selftest():
    ok = True

    def chk(n, c):
        nonlocal ok
        print(("✓" if c else "✗"), n)
        ok = ok and c

    import tempfile
    saved_root = os.environ.get("OC_STORAGE_ROOT")
    with tempfile.TemporaryDirectory(prefix="oc-usage-sweep-") as root:
        os.environ["OC_STORAGE_ROOT"] = root
        repo = os.path.dirname(_TEAM)
        if repo not in sys.path:
            sys.path.insert(0, repo)
        import storage
        storage.activate_scope(storage.OC_CORE_SCOPE, mode="fresh",
                               source_digest="sha256:usage-sweep-selftest")

        chk("ADAPTERS 至少含 gateway + hermes 两探头",
            {a[0] for a in ADAPTERS} >= {"gateway", "hermes"})
        result = sweep()
        chk("sweep 返回每探头一条结果(不因单探头挂而抛)",
            set(result) == {a[0] for a in ADAPTERS})
        chk("单探头失败被隔离(结果里可含 __error__,但 sweep 本身不抛)",
            all(isinstance(value, dict) for value in result.values()))

        chk("没落过盘时 read_state → (None, 0)", read_state() == (None, 0.0))
        write_state({"gateway": {"x": 1}})
        got, at = read_state()
        chk("落盘往返拿回原样", got == {"gateway": {"x": 1}})
        chk("落盘带 at 时间戳", at > 0)
        chk("落点在 Storage ledger.usage 下", state_path().startswith(
            os.path.join(root, "durable", "git", "ledgers", "usage")))
        chk("写完不留 .tmp(原子替换)", not os.path.exists(state_path() + ".tmp"))

    if saved_root is None:
        os.environ.pop("OC_STORAGE_ROOT", None)
    else:
        os.environ["OC_STORAGE_ROOT"] = saved_root

    print("\n" + ("== sweep selftest PASS ==" if ok else "== sweep selftest FAIL =="))
    return 0 if ok else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(_selftest())
    out = sweep()
    # a persistence failure must be loud: the increment is already consumed, and a
    # silent failure leaves the cockpit reading stale data with nobody noticing
    sp = write_state(out)
    print(json.dumps(out, ensure_ascii=False))
    print(f"(采集结果已落盘,座舱快照读这份:{sp})", file=sys.stderr)
