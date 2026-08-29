"""Client for the private Hermes Provider metadata API."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request


class HermesProviderUnavailable(RuntimeError):
    pass


def skill_usage() -> dict[str, dict]:
    base = os.environ.get("OC_HERMES_PROVIDER_URL", "http://hermes-provider:8651").rstrip("/")
    key = os.environ.get("OC_HERMES_PROVIDER_KEY", "")
    headers = {"Accept": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    request = urllib.request.Request(base + "/v1/usage/skills", headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (OSError, ValueError, urllib.error.HTTPError) as error:
        raise HermesProviderUnavailable(type(error).__name__) from error
    profiles = payload.get("profiles") if isinstance(payload, dict) else None
    if payload.get("ok") is not True or not isinstance(profiles, dict):
        raise HermesProviderUnavailable("invalid-provider-response")
    return profiles


__all__ = ["HermesProviderUnavailable", "skill_usage"]
