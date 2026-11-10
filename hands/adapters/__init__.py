"""Data-only execution adapter contracts shared by OC and its Client."""

from .catalog import AgentAdapter, adapter, adapters, public_catalog
from .entrypoints import (
    AgentEntryTarget, capability_tiers, entry_catalog, entry_target, public_entry_catalog,
)

__all__ = [
    "AgentAdapter", "AgentEntryTarget", "adapter", "adapters", "capability_tiers",
    "entry_catalog", "entry_target", "public_catalog",
    "public_entry_catalog",
]
