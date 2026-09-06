"""Fetch the Idea Factory daily index and submit one typed inbox command."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys
import urllib.request


_REPO = os.fspath(Path(__file__).resolve().parents[3])


def _dmz_env() -> tuple[str | None, str | None]:
    values: dict[str, str] = {}
    path = os.path.join(_REPO, "oc_app", "hosts", "dmz_proxy", ".env")
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as stream:
            for line in stream:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, _, value = line.partition("=")
                    values[key.strip()] = value.strip()
    return (os.environ.get("TOP3_URL") or values.get("TOP3_URL"),
            os.environ.get("TOP3_KEY") or values.get("TOP3_KEY"))


def fetch_top3() -> tuple[dict, bytes]:
    url, key = _dmz_env()
    if not url or not key:
        raise RuntimeError("TOP3_URL and TOP3_KEY are required")
    request = urllib.request.Request(url, headers={"Authorization": f"Bearer {key}"})
    with urllib.request.urlopen(request, timeout=30) as response:
        raw = response.read()
    value = json.loads(raw.decode("utf-8"))
    if not isinstance(value, dict):
        raise ValueError("Idea Factory response must be an object")
    return value, raw


def command(data: dict, raw: bytes, *, occurred_at: str | None = None) -> dict:
    date = str(data.get("date") or "").strip()
    items = data.get("top3")
    if len(date) != 10 or not isinstance(items, list):
        raise ValueError("Idea Factory response is incomplete")
    return {
        "date": date,
        "count": min(len(items), 3),
        "source_version": hashlib.sha256(raw).hexdigest()[:24],
        # The upstream date/version pair is the occurrence identity.  Keep its
        # timestamp stable too so a cron retry is the same immutable command.
        "occurred_at": occurred_at or f"{date}T00:00:00Z",
    }


def submit(payload: dict) -> dict:
    base = os.environ.get("OC_APP_BASE_URL", "http://oc-app:8932").rstrip("/")
    token = os.environ.get("OC_FOUNDER_SIGNAL_PRODUCER_TOKEN", "").strip()
    if not token:
        raise RuntimeError("OC_FOUNDER_SIGNAL_PRODUCER_TOKEN is required")
    body = json.dumps(payload, separators=(",", ":")).encode()
    request = urllib.request.Request(
        base + "/internal/v1/founder-signal-commands/idea-top3",
        data=body, method="POST",
        headers={"authorization": f"Bearer {token}", "content-type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def main(argv=None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    data, raw = fetch_top3()
    payload = command(data, raw)
    if "--dry-run" in args:
        print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
        return 0
    print(json.dumps(submit(payload), ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
