"""brain-mcp · _paths -- import bootstrap: adds every subdirectory to sys.path so that
flat `import X` statements still resolve after a directory reshuffle. Follows the same
sys.path-flat pattern as team/materialize (zero import rewrites). server.py and every
selftest do `import _paths` first.

This only handles what's inside the package; lazy mounting for anything reaching outside
brain-mcp (infra/, team/) lives in `_repo.py`.

## Switched from a hardcoded list to automatic traversal

Before this change, the directory list here was hand-written
(`"gate", "intent/serve", "native/kanban", ...`). That made this module's core promise a
lie in practice:

> "The directory structure can be reshuffled as the architecture evolves, without
> triggering a mass import rewrite"

-- which only held true as long as someone remembered to keep that list in sync. Having
the list live in the file while the discipline for maintaining it lived only in a
comment is exactly the shape of mistake this repo has been burned by repeatedly (see the
rule in `verification-plane.md` that this module itself used to violate).

After switching to automatic traversal, **moving a directory genuinely requires changing
nothing here**, and the promise becomes a structural property for the first time.

## Two boundaries

- **`tests/` is excluded**: tests shouldn't be importable by production code; adding it
  to the path would only bloat the module namespace pointlessly.
- **Directories starting with `_` or `.` are excluded** (`__pycache__`, `.venv`, etc.).
- **Traversal order is sorted and fixed**: the order of `sys.path` decides which module
  wins when two share a name; without sorting, "works on my machine" would become
  literally true, since `os.walk`'s order varies across filesystems.

Filenames still have to be globally unique -- that's the cost of flat imports, and it
hasn't changed. New files should carry a domain prefix (`work_store.py` rather than
`store.py`); see `docs/design/brain-mcp-architecture.md` section 3.
"""
import os
import sys

_ROOT = os.path.dirname(os.path.abspath(__file__))
_SKIP = {"tests"}


def _subdirs(root):
    """root and all of its subdirectories (sorted, with the ones that shouldn't go on the path filtered out)."""
    found = [root]
    for dirpath, dirnames, _ in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames
                             if not d.startswith((".", "_")) and d not in _SKIP)
        found += [os.path.join(dirpath, d) for d in dirnames]
    return found


for _p in _subdirs(_ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)
