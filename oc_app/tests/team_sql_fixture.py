"""Explicit isolated schema/owner activation, never used by production hosts."""
from contextlib import contextmanager
from pathlib import Path
import tempfile

from oc_app.bootstrap.storage import configure_storage, storage_runtime
from oc_app.bootstrap.owner_import import initialize_empty


def initialize(path):
    runtime = storage_runtime(Path(path))
    runtime.initialize()
    for dataset in ('team','usage'):
        initialize_empty(dataset=dataset, factory=runtime.relational)
    return runtime


@contextmanager
def fixture():
    with tempfile.TemporaryDirectory(prefix='oc-team-sql-', dir='/tmp') as directory:
        _, runtime = configure_storage(storage_root=directory)
        runtime.initialize()
        for dataset in ('team','usage'):
            initialize_empty(dataset=dataset, factory=runtime.relational)
        yield runtime