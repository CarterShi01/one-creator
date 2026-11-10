"""Small cold capability assembly, with configuration captured once."""

from __future__ import annotations

import os

from .relational import SQLiteFactory, SQLitePolicy
from .migrations import MigrationRegistry, migrate
from .files import FileStore as PosixFileStore

if os.name == "nt":
    from .providers.local.windows_files import WindowsFileStore as FileStore
else:
    FileStore = PosixFileStore


class StorageRuntime:
    def __init__(self, *, path, migrations, policy: SQLitePolicy | None = None, catalog=None):
        self.catalog = catalog
        self.relational = SQLiteFactory(path, MigrationRegistry(migrations), policy)

    @classmethod
    def from_catalog(cls, catalog, *, migrations, policy=None):
        catalog.pin_root()
        return cls(path=catalog.location("oc.object-db").path,
                   migrations=migrations, policy=policy, catalog=catalog)

    def files(self, store_id, *, lock_root=None, **scope):
        """Cold file capability; callers still own Desk policy/native root routing."""
        if self.catalog is None:
            raise ValueError("file addressing requires an explicitly injected catalog")
        location = self.catalog.location(store_id, **scope)
        if location.backend.kind.value != "filesystem":
            raise ValueError("file capability requires a filesystem store")
        return FileStore(location.root / location.relative_path, lock_root=lock_root)

    def initialize(self):
        return migrate(self.relational, initialize=True)

    def upgrade(self, *, migration_inputs=None):
        return migrate(self.relational, migration_inputs=migration_inputs)

    def check(self):
        if self.catalog is not None:
            from .activation import OBJECT_DB_SCOPE, require_activation
            require_activation(OBJECT_DB_SCOPE, self.catalog)
        return self.relational.check()
