"""Read-only Task sources for the Cockpit snapshot."""

from task_authorities import AuthoritySnapshot
from task_store import TaskStore
from hermes_backend import BACKEND_REF, HermesTaskBackend


def brain(limit=500, store=None):
    """Read Brain-owned Tasks without creating or migrating the Store."""
    source = store or TaskStore.open_existing()
    maximum = max(1, min(int(limit), 500))
    return source.snapshot_tasks(maximum)


def legacy(limit=500, adapter=None, authority=None):
    """Project active non-OC Hermes Cards as virtual Tasks; never persist them."""
    maximum = max(1, min(int(limit), 1000))
    directory = authority or AuthoritySnapshot()
    backend = adapter or HermesTaskBackend()
    tasks = []
    seen_boards = set()
    for project_ref in sorted(directory.projects):
        project = directory.projects[project_ref]
        board = project.get("board") or project_ref[len("project://"):]
        if board in seen_boards:
            continue
        seen_boards.add(board)
        for task in backend.legacy_tasks(board, project_ref):
            task["_snapshot"] = {
                "evidenceRefs": [], "binding": None, "attempt": None, "legacy": True}
            tasks.append(task)
            if len(tasks) >= maximum:
                return tasks
    return tasks


__all__ = ["BACKEND_REF", "brain", "legacy"]