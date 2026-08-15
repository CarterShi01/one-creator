"""brain-mcp · _paths — import bootstrap: adds every subdirectory to sys.path, so flat `import X`
statements keep resolving across refactors. Follows the same sys.path-flat pattern as
the repository's historical flat-import convention (zero import rewrites). server.py and every
selftest do `import _paths` first.

This only handles what's inside the package; the lazy mounts that reach outside brain-mcp (infra/,
team/) live in `_repo.py`.

## Switched from a hardcoded list to automatic traversal

This used to be a hand-written list of directories (`"gate", "intent/serve", "native/kanban", ...`).
That made the module's core promise a lie in practice:

> "the directory structure can be reshuffled as the architecture evolves, without triggering a mass
> import rewrite"

-- which only held true as long as someone remembered to update this list in lockstep. The list lived
in a file while the discipline lived only in a comment, which is exactly the shape of mistake this
repo has been burned by repeatedly.

With automatic traversal, moving a directory genuinely requires changing nothing here, and the
promise becomes a structural property for the first time instead of a discipline someone has to
remember.

## Two boundaries

- `tests/` is excluded: test code shouldn't be importable from production code, and putting it on
  the path would only bloat the module namespace pointlessly.
- Directories starting with `_` or `.` are excluded (`__pycache__`, `.venv`, etc).
- Traversal order is sorted and fixed: `sys.path` ordering decides which of two same-named modules
  wins, and skipping the sort would let "works on my machine" become literally true, since
  `os.walk`'s order varies across filesystems.

File names still have to be globally unique -- that's the price of flat imports, unchanged. Give new
files a domain prefix (`work_store.py`, not `store.py`).
"""
import os
import sys

_ROOT = os.path.dirname(os.path.abspath(__file__))
_SKIP = {"tests"}


def _subdirs(root):
    """root and all of its subdirectories (sorted, with anything that shouldn't be on the path filtered out)."""
    found = [root]
    for dirpath, dirnames, _ in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames
                             if not d.startswith((".", "_")) and d not in _SKIP)
        found += [os.path.join(dirpath, d) for d in dirnames]
    return found


for _p in _subdirs(_ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)
