#!/usr/bin/env python3
"""Provider-home business facade only. Retired OC JSON routes are not exported.

Historical OC ledgers are explicit owner_import inputs, never runtime paths.
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.dirname(_HERE)

def resolve_hermes_home(team_dir=None):
    """Resolve the managed Hermes Provider Home through Storage only.

    ``team_dir`` is retained for source compatibility and deliberately ignored.
    """
    if _REPO not in sys.path:
        sys.path.append(_REPO)
    import storage
    if not storage.configured():
        raise RuntimeError("OC_STORAGE_ROOT is required for Hermes Provider Home")
    storage.root(required=True)
    return os.fspath(storage.provider_home("hermes").path)
