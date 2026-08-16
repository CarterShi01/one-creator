"""brain-mcp - projection/adapters/usage: a read-only adapter over cost/usage data.

Source of truth: what the merged usage probes (`team/governance/usage/sweep.py`) have written to disk,
not the probes themselves.

## This module no longer runs sweep; it reads what cron has already written

This used to call `sweep.sweep()` directly on every snapshot. The problem wasn't speed, it was that
the call isn't actually read-only: every pull-adapter advances its own last-seen cursor (sweep.py's
own header notes it's idempotent -- run it twice back to back and the second delta comes back empty).
Putting that on the HTTP request path caused three layers of damage:

1. Declaration-vs-reality drift: a module that calls itself a "read-only adapter" was writing to
   disk.
2. The numbers were meaningless: the panel was showing "delta since the last snapshot was built,"
   a figure that drifts with the polling interval and isn't a number anyone actually wants to see.
3. It competed with the accounting cron for the same delta: whichever ran first consumed it, and the
   other side saw nothing. The usage ledger could under-record purely because someone happened to
   have the panel open. That's a data-correctness bug, not a performance one.

Now: collection runs only via cron (the `usage-sweep` component in `infra/core/components.yaml`), and
results land in Storage's `ledger.usage`; this module only reads. The cursor advances exactly once,
and the panel shows the figures from the last collection cycle.

The cost of this has to be stated plainly: the freshness of these numbers is however old the last
collection was, so `at`/`stale` are both emitted alongside the data -- this never pretends to be
real-time. A failed read raises, which turns into `sources.usage.ok=false`, and the panel shows "data
unavailable" rather than a wall of zeros that could be mistaken for "nothing was spent this period."
Same stance as `adapters/health`: stale data is more dangerous than an error.

`gateway_scrape` is exactly the dead probe documented elsewhere; never assume it has data.
"""
import os
import time

import _repo

# How old counts as stale. Defaults to 2 days, twice the usage-sweep cron's cadence (daily at
# 09:45) -- allows one missed run without falsely flagging stale. Before changing this value, check
# the cron's actual frequency first (the usage-sweep component in
# `infra/core/components.yaml`): a threshold shorter than the cron interval means it always shows
# stale, which is as useless as having no threshold at all.
STALE_S = float(os.environ.get("OC_USAGE_STALE_S", "172800"))


def _sweep_mod():
    """Only ever used to get its `read_state`. Never calls its `sweep()` -- that would advance the cursor (see the module docstring)."""
    _repo.ensure_usage()
    import sweep as S
    return S


def read():
    """Reads the most recent collection results. Runs no probes and advances no cursors.

    Returns `{"at": epoch, "results": {...}, "age_s": ..., "stale": bool}`

    Raises if nothing has ever been written to disk -- `snapshot.build()`'s `probe()` turns that into
    `sources.usage = {ok: false, error: ...}`, and the panel shows "usage hasn't been collected yet"
    accordingly.
    """
    S = _sweep_mod()
    results, at = S.read_state()
    if results is None:
        raise FileNotFoundError(
            "用量采集结果不存在 —— 先跑一次 `python3 team/governance/usage/sweep.py`"
            "(它会落盘到 Storage ledger.usage)")
    age = time.time() - at
    return {"at": at, "results": results, "age_s": age, "stale": age > STALE_S}


def probe_status(results):
    """Translates per-probe pass/fail into a sources-style summary: `{probe_name: bool}`."""
    out = {}
    for name, res in (results or {}).items():
        out[name] = not (isinstance(res, dict) and "__error__" in res)
    return out


def selftest():
    """Contract test: pins `sweep`'s on-disk read surface. If the upstream changes, this goes red first."""
    S = _sweep_mod()
    for fn in ("read_state", "write_state", "state_path"):
        assert hasattr(S, fn), f"sweep.{fn} 不存在:上游落盘读面变了,usage 适配器需跟进"
    return True
