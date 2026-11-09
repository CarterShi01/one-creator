"""Hands-owned execution providers.

Selecting a provider lives here, outside any one provider package, so a
deployment without an Agent runtime never imports one.
"""

from __future__ import annotations

import os

from .disabled import DisabledHandsProvider


def configured_hands_provider():
    kind = os.environ.get("OC_HANDS_PROVIDER", "disabled").strip().lower()
    if kind in {"", "disabled"}:
        return DisabledHandsProvider()
    if kind != "omnigent":
        raise RuntimeError(f"unsupported OC_HANDS_PROVIDER: {kind}")
    from .omnigent.provider import provider_from_environment

    return provider_from_environment()


__all__ = ["DisabledHandsProvider", "configured_hands_provider"]
