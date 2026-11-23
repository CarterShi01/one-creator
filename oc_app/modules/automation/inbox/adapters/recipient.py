"""The deployment-bound recipient of deterministic producers."""

from __future__ import annotations

import os

from ..domain.model import principal_ref


def configured_recipient_ref() -> str:
    """Return the deployment-bound recipient for deterministic producers.

    Account roles do not imply an inbox routing policy: a deployment may have
    several active owners.  The composition root therefore requires one
    explicit principal ref instead of guessing from role or login activity.
    MessageApplication still verifies that the selected principal is active at
    command time.
    """

    value = os.environ.get("OC_MESSAGE_RECIPIENT_REF", "").strip()
    try:
        return principal_ref(value)
    except ValueError:
        raise RuntimeError(
            "OC_MESSAGE_RECIPIENT_REF must be an explicit principal:// reference"
        ) from None


__all__ = ["configured_recipient_ref"]
