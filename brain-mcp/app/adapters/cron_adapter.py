"""brain-mcp · projection/adapters/cron -- read-only adapter over
scheduled jobs.

Source of truth: **hermes-agent's `cron.jobs`** (the webui's
`/api/crons` reads the exact same data via `from cron.jobs import
list_jobs`). OC and the webui are two peer consumers of this data, with
no dependency between them.

The question this answers is "**what is the system doing on its own
while I'm not watching**": which jobs are scheduled, when each runs
next, and how the last run went. This is a capacity fact the founder
needs visibility into, and one Cockpit currently has none of.

This module is **read-only, and never writes** -- the projection layer's
job is to project, and write actions have no business hiding in here.
`selftest_projection_board.py` statically enforces this (any
create/update/delete/run_job appearing in this file fails the check).

Cockpit's cron read/write surface lives elsewhere:
`native/cron/cron_tools.py` + `intent/cockpit/cron_api.py`, gated by
`CRON_INTENTS` and exclusive to the founder's cockpit. Body content
(prompt/script) filtering still happens in
`kernel/boundary/egress.py::cron_job` (a constructive allowlist) -- **the
snapshot only ever carries metadata**, and body content only comes out
through on-demand detail views (same pattern as `kanban_card`).
"""
import _repo


def _jobs():
    _repo.ensure_brain_mcp()
    # fetched through the anti-corruption layer, never a direct `import cron` -- across all of OC, only hermes_native is allowed to know Hermes's package.
    import hermes_native
    return hermes_native.cron_jobs()


def jobs(include_disabled=True):
    """Returns every cron job as-is (redaction is egress's job).

    **Disabled jobs are included by default**: a job that's been turned
    off is exactly the one that most needs to stay visible -- "I thought
    it was still running" is the most expensive kind of
    misunderstanding. The UI marks it disabled instead of letting it
    vanish from the list.

    cron unreachable -> **raises** (caught by `probe()` and turned into
    `sources.cron.ok=false`). Deliberately never returns `[]`: an empty
    list means "checked, and there are zero jobs," which is a different
    fact from "couldn't check."
    """
    J = _jobs()
    got = J.list_jobs(include_disabled=include_disabled)
    # list_jobs may hand back a dataclass/object; normalize to dict before handing off to egress (which only understands .get()).
    out = []
    for job in (got or []):
        if isinstance(job, dict):
            out.append(job)
        elif hasattr(job, "__dict__"):
            out.append(dict(vars(job)))
        else:
            # an unrecognized shape is **skipped**, never padded with a placeholder -- a half-populated job is more misleading than no job at all.
            continue
    return out
