"""brain-mcp · projection/adapters/usage -- a read-only adapter over cost/usage data.

Source of truth: what the usage-probe aggregation (`team/team-ops/usage/sweep.py`) has
written to disk, not the probes themselves.

## This module no longer runs sweep; it reads what cron has already written

This used to call `sweep.sweep()` directly on every snapshot. The problem wasn't speed --
it was that **it isn't read-only**: every pull-adapter advances its own last-seen cursor
(as `sweep.py`'s own header notes: "idempotent -- running it twice in a row gives an
empty delta the second time"). Putting that on an HTTP request path had three
consequences:

1. **A gap between declared and actual behavior**: a module that calls itself a
   "read-only adapter" was writing to disk.
2. **A meaningless measurement window**: the panel showed "the delta since the last
   snapshot was built" -- a number that drifts with the polling interval, and not a
   window anyone actually wants to look at.
3. **A race with the accounting cron job over the same delta**: whichever ran first
   consumed it, and the other side saw nothing. **The usage ledger could under-record
   simply because someone happened to have the panel open.** That's a data-correctness
   bug, not a performance one.

Now: collection only happens via cron (the `usage-sweep` component in
`infra/core/components.yaml`), with results landing in Storage's `ledger.usage`; this
module only reads. The cursor advances exactly once, and the panel shows "the last
collection cycle" as its measurement window.

The cost of this needs to be stated plainly: the freshness of these numbers equals the
time of the last collection, so `at`/`stale` are always emitted alongside the data --
**never pretending this is real-time.** If nothing can be read, this raises ->
`sources.usage.ok=false`, and the panel shows "unavailable" rather than a wall of zeros
that would be misread as "nothing was spent this cycle." Same stance as
`adapters/health`: stale data is more dangerous than an outright error.

`gateway_scrape` is a probe known to be dead; its data should never be assumed to exist.
"""
import os
import time

import _repo

# How long before data counts as stale. Defaults to 2 days, twice the usage-sweep
# cron's interval (it runs daily at 09:45), so that missing one run doesn't
# immediately flag it stale. Before changing this value, confirm the cron
# frequency first (the usage-sweep component in `infra/core/components.yaml`): a
# threshold shorter than the cron interval would make the data show as stale
# permanently, which is as useless as having no threshold at all.
STALE_S = float(os.environ.get("OC_USAGE_STALE_S", "172800"))


def _sweep_mod():
    """Only used to reach its `read_state`. Never calls its `sweep()` -- that would advance the cursor (see the module docstring)."""
    _repo.ensure_usage()
    import sweep as S
    return S


def read():
    """Read the most recent collection result. Runs no probes and advances no cursor.

    -> `{"at": epoch, "results": {...}, "age_s": ..., "stale": bool}`

    Raises if nothing has ever been written to disk -- `snapshot.build()`'s
    `probe()` turns that into `sources.usage = {ok: false, error: ...}`, and the
    panel shows "usage hasn't been collected yet" accordingly.
    """
    S = _sweep_mod()
    results, at = S.read_state()
    if results is None:
        raise FileNotFoundError(
            "用量采集结果不存在 —— 先跑一次 `python3 team/team-ops/usage/sweep.py`"
            "(它会落盘到 Storage ledger.usage)")
    age = time.time() - at
    return {"at": at, "results": results, "age_s": age, "stale": age > STALE_S}


def probe_status(results):
    """Translate per-probe success/failure into a sources-style summary: `{probe name: bool}`."""
    out = {}
    for name, res in (results or {}).items():
        out[name] = not (isinstance(res, dict) and "__error__" in res)
    return out


def selftest():
    """Contract test watching `sweep`'s on-disk read surface. If upstream changes shape, this test goes red first."""
    S = _sweep_mod()
    for fn in ("read_state", "write_state", "state_path"):
        assert hasattr(S, fn), f"sweep.{fn} 不存在:上游落盘读面变了,usage 适配器需跟进"
    return True
