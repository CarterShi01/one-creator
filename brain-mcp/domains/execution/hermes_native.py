"""Hermes provider anti-corruption layer for cron runtime only.

Hermes remains OC's resident external-interaction Agent.  Its kanban authority is
retired; Backlog owns Cards and ``oc.db`` owns run serialization/events.  This
module therefore exposes only the provider-native cron surfaces still in use.
"""
import os
import sys

# Getting hermes_cli onto the path: (1) inside the container it's already
# importable; (2) locally/in selftest, OC_HERMES_SRC points at vendor/hermes-agent;
# (3) otherwise, fall back to probing the repo's own vendor/hermes-agent (same
# pattern as routing/workflow). All three coexist; whichever resolves first wins.
_SRC = os.environ.get("OC_HERMES_SRC")
if _SRC and _SRC not in sys.path:
    sys.path.insert(0, _SRC)
# Fixed a real bug: this used to be a single `".."`, which resolved to
#   `brain-mcp/domains/vendor/hermes-agent` -- a path that doesn't exist, so probe
#   (3) above ("fall back to probing the repo's own vendor/hermes-agent") had never
#   actually worked; it had simply been masked the whole time by probe (2)
#   (`OC_HERMES_SRC`). This file lives under `domains/execution/`, so it takes three
#   levels to reach the repo root: execution -> domains -> brain-mcp -> repo.
_VENDOR = os.path.abspath(os.path.join(
    os.path.dirname(__file__), "..", "..", "..", "vendor", "hermes-agent"))
if os.path.isdir(_VENDOR) and _VENDOR not in sys.path:
    sys.path.insert(0, _VENDOR)

_CRON = None


def cron_jobs():
    """Lazily import and cache-return Hermes's `cron.jobs` (the one and only place in
    all of OC that imports it directly).

    Every import site on the Hermes Provider side is collected into this module, so
    an upstream change only ever needs a fix in this one place. cron is a
    Hermes-Provider-native authority (the webui reads the same data too); unlike the
    now-retired Hermes Kanban, this does not grant the Provider any OC business
    authority.

    The module this function returns carries write capability
    (`create_job`/`update_job`/`remove_job`/...). The division of responsibility here
    is deliberate, don't blur it:
      - `app/adapters/cron_adapter.py` -- a read-only projection feeding the
        snapshot, which never calls any write function (enforced by selftest).
      - `native/cron/cron_tools.py`   -- the cockpit's read-write surface, gated by
        `CRON_INTENTS`, founder-cockpit-only.
    Body content (prompt/script) never enters the snapshot
    (`kernel/boundary/egress.py::cron_job` only emits `has_prompt`/`has_script`); it
    only appears in on-demand detail views -- the same "body has exactly one exit"
    discipline `kanban_card` follows.

    On a bare host with no hermes installed, this raises ImportError, which
    `probe()` catches and turns into `sources.cron.ok=false`.
    """
    global _CRON
    if _CRON is None:
        from cron import jobs as _m  # <- the one place that imports cron.jobs directly
        _CRON = _m
    return _CRON


_CRON_SCHED = None


def cron_scheduler():
    """Lazily import and cache-return Hermes's `cron.scheduler` (the one and only place
    in all of OC that imports it directly).

    This exists solely for `run_job` (the cockpit's "run now"). It deliberately never
    touches its private symbols (`_deliver_result` / `SILENT_MARKER` /
    `_KNOWN_DELIVERY_PLATFORMS`) -- the whole point of not coupling to upstream's
    private surface is that anything starting with an underscore can change upstream
    without notifying anyone.

    This creates one behavioral difference users need to know about: a run triggered
    manually from the cockpit stores its output and writes back last_run, but does
    NOT deliver to channels like Feishu/Telegram (that delivery logic lives inside
    those private symbols). A run triggered on schedule still delivers normally.

    On a bare host with no hermes installed, this raises ImportError, which the
    caller catches and turns into `cron-runtime-unavailable`.
    """
    global _CRON_SCHED
    if _CRON_SCHED is None:
        from cron import scheduler as _m  # <- the one place that imports cron.scheduler directly
        _CRON_SCHED = _m
    return _CRON_SCHED
