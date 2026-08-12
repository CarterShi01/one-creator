"""Compatibility shim -- the real implementation has moved down to
`domain/atomic_file.py`.

## Why it moved down

The declaration layer's write mechanics (cross-process locking + atomic
writes) are needed by `domain/store.py`, and the dependency direction
must always be **brain-mcp -> domain -> citizen**, never reversed.
Leaving this in `brain-mcp/kernel/` would make `domain/` depend back on
brain-mcp.

## Why keep a shim instead of updating every call site

There are 4 places in the repo that do `import atomic_file`
(`kernel/oc_export.py`, `usecases/appliers.py`,
`domains/project/projects_registry.py`, plus 2 selftests;
`domains/execution/kanban_export.py` was retired along with Hermes
kanban). The shim lets those call sites stay **unchanged**, while the
whole repo still has **exactly one real implementation**. Once all seven
citizens have migrated, this shim can be deleted and those 5 call sites
updated -- the move itself doesn't bundle in a refactor.

## Why `sys.path.append` instead of `insert(0)`

**The append is load-bearing, not incidental.** The repo root has three
packages -- `project/`, `team/`, `infra/` -- that share names with
brain-mcp's own flat modules (`domains/project/project.py`,
`app/adapters/team.py`, `app/adapters/infra.py`). brain-mcp's own path is
inserted at position 0 by `_paths.py`, so as long as the repo root is
**appended at the end**, those three names still resolve to brain-mcp's
modules and existing behavior stays byte-for-byte identical; `domain` /
`goal` have no name collision and resolve to the repo-root packages.

Switching to `insert(0, REPO)` would make `import project` silently
resolve to a different module -- a wide-reaching, invisible behavior
change.

## Why import through the package rather than load by path

Loading by file path (the `_repo._public_api()` approach) produces a
**second module object**, which means `_THREAD_LOCKS` ends up
duplicated -- the in-process thread lock stops working (leaving only the
flock fallback). Importing through the package guarantees brain-mcp and
`domain.store` share the exact same lock table.
"""
import os as _os
import sys as _sys

_REPO = _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
if _REPO not in _sys.path:
    _sys.path.append(_REPO)          # append, not insert(0) -- see above

from domain import atomic_file as _module   # noqa: E402

file_lock = _module.file_lock
write_text = _module.write_text
append_text = _module.append_text
update_json = _module.update_json

__all__ = ["file_lock", "write_text", "append_text", "update_json"]
