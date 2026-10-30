#!/usr/bin/env python3
"""Issue the disposable Account session used only by isolated system E2E.

The contract stack exercises the same Account signature and live epoch checks as
production after WorkOS admission. It never emulates WorkOS and cannot mint a
session with a production secret: the runner must supply the exact synthetic
fixture secret below.
"""

from __future__ import annotations

import os
import sys

from oc_app.modules.account.adapters.session_tokens import issue


SECRET_ENV = "OC_SYSTEM_E2E_ACCOUNT_SESSION_SECRET"
SYNTHETIC_SECRET = "synthetic-system-e2e-session-material-32-bytes"


def main() -> int:
    secret = os.environ.get(SECRET_ENV, "")
    if secret != SYNTHETIC_SECRET:
        raise RuntimeError("isolated system E2E requires its exact synthetic session secret")
    token = issue(
        {"id": "e2e-owner", "session_epoch": 1},
        secret=secret,
        ttl_seconds=7200,
    )
    sys.stdout.write(token)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
