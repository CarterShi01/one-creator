"""brain-mcp - projection/adapters/memory: the read-only memory adapter
(FIELD-MAP sec 1.8).

Source of truth: **project** memory, read through
`brain-mcp/domains/memory/memory_tools.py`.

Warning: **only ever call `list_()`, never `read()`/`search()`.** The
snapshot is metadata-only: **memory body text never enters the
snapshot.** This only emits an index (name/path/timestamp).

Warning: **project dimension only, never the profile dimension**
(correction from the Track B brief sec 2): `memory_tools.list_()` also
returns `global` entries (filenames + byte counts for `MEMORY.md`/
`USER.md`/`global-notes.md`) -- that's a curated snapshot, out of scope
for this line of work, so this module deliberately **does not consume
it** and projects only `projects`.

This resolves an apparent contradiction: one ADR says the panel can edit
memory, while another says the snapshot must never carry memory body
text -- the way both hold at once is "**the snapshot gives you the
index, editing goes through intent**": what you submit from the panel
is a write intent (containing the new content), which is validated in
the private domain and applied through the existing write path; the
panel never needs to first pull the old body text out to the public
network.
"""
import os

import _repo
import egress as W


def _tools():
    _repo.ensure_brain_mcp()
    import memory_tools as M
    return M


def index(slug=None):
    """Memory index -- **names and sizes only, no body text**.

    Warning: **source missing != source empty**: when the Storage
    Memory root doesn't exist, this **raises**, so the probe reports
    `ok:false` instead of silently returning an empty list.
    A quiet empty list means "you think you're observing, but the probe
    is actually dead" -- the same failure shape as the `gateway_scrape`
    dead-probe incident.
    """
    M = _tools()
    res = M.list_(slug=slug) or {}
    root = res.get("root")
    if root and not os.path.isdir(root):
        raise FileNotFoundError(f"记忆根不存在:{root}")
    items = list(res.get("projects") or [])
    return W.index(items)
