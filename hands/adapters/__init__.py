"""Data-only execution adapter contracts shared by OC and its Client."""

from .catalog import AgentAdapter, adapter, adapters, entry_capabilities, public_catalog
from .entrypoints import (
    AgentEntryTarget, capability_tiers, entry_catalog, entry_target, public_entry_catalog,
)

__all__ = [
    "AgentAdapter", "AgentEntryTarget", "adapter", "adapters", "capability_tiers",
    "entry_capabilities", "entry_catalog", "entry_target", "public_catalog",
    "public_entry_catalog",
]
