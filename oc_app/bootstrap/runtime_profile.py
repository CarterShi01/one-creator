"""Runtime depth selected before optional provider modules are imported."""

from __future__ import annotations

import os
from collections.abc import Mapping

RUNTIME_PROFILES = frozenset({"operator", "personal"})


def selected_runtime_profile(environment: Mapping[str, str] | None = None) -> str:
    """Return the closed composition profile; keep current installs compatible."""

    values = os.environ if environment is None else environment
    profile = str(values.get("OC_RUNTIME_PROFILE", "operator")).strip().lower()
    if profile not in RUNTIME_PROFILES:
        raise ValueError("OC_RUNTIME_PROFILE must be operator or personal")
    return profile


__all__ = ["RUNTIME_PROFILES", "selected_runtime_profile"]
