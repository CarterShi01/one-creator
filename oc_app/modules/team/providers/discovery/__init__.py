"""External source adapters; no Team declaration or installation authority."""

from .registry import DiscoverySourceAdapter, DiscoverySourceRegistry
from .sources import DiscoverySources

__all__ = ["DiscoverySourceAdapter", "DiscoverySourceRegistry", "DiscoverySources"]
