"""Thin no-agent client for fixed OC App maintenance operations."""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request


OPERATIONS = {"learning-report": "/v1/internal/maintenance/learning-report"}


def trigger(operation: str, *, base_url: str | None = None) -> dict:
    try:
        path = OPERATIONS[operation]
    except KeyError as error:
        raise ValueError("unknown maintenance operation") from error
    key = os.environ.get("OC_MAINTENANCE_KEY", "")
    if not key:
        raise RuntimeError("OC_MAINTENANCE_KEY is required")
    base = (base_url or os.environ.get("OC_APP_BASE_URL") or "http://oc-app:8932").rstrip("/")
    request = urllib.request.Request(base + path, data=b"{}", method="POST", headers={
        "Authorization": "Bearer " + key,
        "Content-Type": "application/json",
        "Accept": "application/json",
    })
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        raise RuntimeError("maintenance HTTP %s" % error.code) from error
    if not isinstance(result, dict) or result.get("ok") is not True:
        raise RuntimeError("maintenance operation failed")
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=sorted(OPERATIONS))
    parser.add_argument("--oc-app")
    options = parser.parse_args(list(sys.argv[1:] if argv is None else argv))
    try:
        result = trigger(options.operation, base_url=options.oc_app)
    except Exception as error:  # noqa: BLE001 - cron needs a visible non-zero error
        print(f"maintenance trigger failed:{type(error).__name__}:{error}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
