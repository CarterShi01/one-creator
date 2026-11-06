"""Hermes source root, independent of the enclosing checkout/project name."""
from pathlib import Path

HERMES_ROOT = Path(__file__).resolve().parent


def source_root(root=None):
    """Explicit roots denote Hermes itself, never a containing OC workspace."""
    return HERMES_ROOT if root is None else Path(root).resolve()