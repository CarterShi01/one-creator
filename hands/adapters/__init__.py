"""Data-only execution adapter contracts shared by OC and its Client."""

from .catalog import AgentAdapter, adapter, adapters, public_catalog

__all__ = ["AgentAdapter", "adapter", "adapters", "public_catalog"]
