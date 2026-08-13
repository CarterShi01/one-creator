"""OC Storage Custody public boundary."""

from .api import (catalog, collection_path, configured, container_path, describe, inventory, location,
                  provider_home, root, spec)
from .model import (Durability, Location, Medium, NormalRead, Scope,
                    StorageError, StorageLocationError, StorageRootMissing,
                    StoreSpec)
from .activation import (MEMORY_WORK_SCOPE, OBJECT_DB_SCOPE, OC_CORE_SCOPE,
                         PROVIDER_HERMES_SCOPE,
                         StorageActivationError, activate_scope, read_activation,
                         require_activation, revoke_scope)
from .desk import (Desk, DeskAuditError, DeskConflict, DeskError, DeskNotFound,
                   DeskQuotaExceeded, DeskTypeError, desk_ref, parse_desk_ref)

__all__ = [
    "Durability", "Location", "Medium", "NormalRead", "Scope",
    "StorageActivationError", "StorageError", "StorageLocationError",
    "StorageRootMissing", "StoreSpec", "MEMORY_WORK_SCOPE", "OBJECT_DB_SCOPE", "OC_CORE_SCOPE",
    "PROVIDER_HERMES_SCOPE", "activate_scope", "revoke_scope",
    "Desk", "DeskAuditError", "DeskConflict", "DeskError", "DeskNotFound",
    "DeskQuotaExceeded", "DeskTypeError", "desk_ref", "parse_desk_ref",
    "catalog", "collection_path", "configured", "container_path", "describe", "inventory", "location",
    "provider_home", "read_activation", "require_activation", "root", "spec",
]
