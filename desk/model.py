"""Desk business identities and public errors."""

from storage.desk import (DeskAuditError, DeskConflict, DeskError, DeskNotFound,
                          DeskQuotaExceeded, DeskTypeError, desk_ref,
                          parse_desk_ref)

__all__ = ["DeskAuditError", "DeskConflict", "DeskError", "DeskNotFound",
           "DeskQuotaExceeded", "DeskTypeError", "desk_ref", "parse_desk_ref"]
