"""First-class Central Desk authority."""

from .api import manager
from .manager import DeskManager
from .model import desk_ref, parse_desk_ref

__all__ = ["DeskManager", "desk_ref", "manager", "parse_desk_ref"]
