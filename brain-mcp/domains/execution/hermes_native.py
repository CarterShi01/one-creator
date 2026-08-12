"""Hermes provider anti-corruption layer for cron runtime only.

Hermes remains OC's resident external-interaction Agent.  Its kanban authority is
retired; Backlog owns Cards and ``oc.db`` owns run serialization/events.  This
module therefore exposes only the provider-native cron surfaces still in use.
"""
import os
import sys

# Putting hermes_cli on the path: 1. inside the container it's importable already; 2. locally/in
# selftests, OC_HERMES_SRC points at vendor/hermes-agent; 3. otherwise it falls back to probing the
# repo's own vendor/hermes-agent (same pattern as routing/workflow). All three coexist, first match
# wins.
_SRC = os.environ.get("OC_HERMES_SRC")
if _SRC and _SRC not in sys.path:
    sys.path.insert(0, _SRC)
# Fixed a real bug here: this used to be a single `".."`, which resolved to
#   `brain-mcp/domains/vendor/hermes-agent` -- a path that doesn't exist. That meant probe 3 (falling
#   back to the repo's own vendor/hermes-agent) had never actually worked; the bug had simply been
#   masked the whole time by path 2 (`OC_HERMES_SRC`) taking priority. This file lives under
#   `domains/execution/`, so it takes three levels to reach the repo root: execution -> domains ->
#   brain-mcp -> repo.
_VENDOR = os.path.abspath(os.path.join(
    os.path.dirname(__file__), "..", "..", "..", "vendor", "hermes-agent"))
if os.path.isdir(_VENDOR) and _VENDOR not in sys.path:
    sys.path.insert(0, _VENDOR)

_CRON = None


def cron_jobs():
    """Lazily imports and caches Hermes's `cron.jobs` (the single place in all of OC that imports it
    directly).

    Every import site for Hermes's Provider side is collected into this one module, so an upstream
    change only requires fixing one place. cron is Hermes's Provider-native authority (the webui
    reads the same data) -- unlike the now-retired Hermes Kanban, this does not grant the Provider
    any OC business authority.

    The module this function returns carries write capability (`create_job`/`update_job`/
    `remove_job`/...). The division of responsibility here is deliberate, so don't blur it:
      - `app/adapters/cron_adapter.py` is a read-only projection that feeds the snapshot and never
        calls a write function (a selftest guards this);
      - `native/cron/cron_tools.py` is the cockpit's read-write surface, gated by `CRON_INTENTS`,
        exclusive to the founder's cockpit.
    Body content (prompt/script) never enters the snapshot (`kernel/boundary/egress.py::cron_job`
    only emits `has_prompt`/`has_script`), and only appears in on-demand detail views -- the same
    "body has exactly one exit" discipline that `kanban_card` follows.

    On a bare host with no hermes, this raises ImportError, which `probe()` turns into
    `sources.cron.ok=false`.
    """
    global _CRON
    if _CRON is None:
        from cron import jobs as _m  # <- the one place that imports cron.jobs directly
        _CRON = _m
    return _CRON


_CRON_SCHED = None


def cron_scheduler():
    """Lazily imports and caches Hermes's `cron.scheduler` (the single place in all of OC that imports it
    directly).

    This exists only for `run_job` (the cockpit's "run now" action). It deliberately never touches
    its private symbols (`_deliver_result` / `SILENT_MARKER` / `_KNOWN_DELIVERY_PLATFORMS`) -- the
    whole point of keeping this boundary is never coupling to the upstream's private surface, since
    anything behind an underscore can change on the upstream side without notifying anyone.

    That produces one user-facing behavior difference worth calling out explicitly: a run triggered
    manually from the cockpit stores its output and writes back last_run, but does not deliver to
    Lark/Telegram/etc (the delivery logic lives inside those private symbols). A run triggered by the
    schedule still delivers as normal.

    On a bare host with no hermes, this raises ImportError, which the caller turns into
    `cron-runtime-unavailable`.
    """
    global _CRON_SCHED
    if _CRON_SCHED is None:
        from cron import scheduler as _m  # <- the one place that imports cron.scheduler directly
        _CRON_SCHED = _m
    return _CRON_SCHED
