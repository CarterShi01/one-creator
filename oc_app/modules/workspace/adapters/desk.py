"""Storage-owned principal Desk adapter."""

from pathlib import Path
from typing import Callable

from storage.api import StorageCatalog
from storage.desk import Desk
from storage.activation import CONTEXT_FILES_SCOPE, require_activation
from storage.model import validate_scope_value
from storage.adapters.filesystem import DirectoryBoundary
from storage.activation import StorageActivationError
import os


class DeskFactory:
    def __init__(self, root: str | Path | StorageCatalog,
                 *, audit: Callable[[dict], None] | None = None,
                 **policy) -> None:
        self.root, self.audit = root, audit
        self.policy = policy

    def for_principal(self, principal: str) -> Desk:
        if not isinstance(self.root, StorageCatalog):
            raise ValueError("central Desk requires an explicitly activated Catalog")
        evidence = require_activation(CONTEXT_FILES_SCOPE, self.root)
        selected = evidence.get("evidence", {})
        if selected.get("format") != "oc.context-cutover/2" or selected.get("authority") != "central-desk":
            raise PermissionError("central Desk requires reviewed context cutover evidence")
        owner = validate_scope_value("principal", selected.get("owner", ""))
        location = self.root.location("desk.files")
        root = location.root / location.relative_path
        # An activated but missing/replaced mount is NOT a fresh empty Desk.
        with DirectoryBoundary(root).open_dir() as fd:
            info = os.fstat(fd)
            if selected.get("target_identity") != [info.st_dev, info.st_ino]:
                raise StorageActivationError("central Desk root identity changed; explicit recovery activation required")
        return Desk(root, principal, owner=owner, audit=self.audit, initialize=False, **self.policy)


__all__ = ["DeskFactory"]
