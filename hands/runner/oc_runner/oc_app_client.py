#!/usr/bin/env python3
"""Stdlib REST client for OC App's Runner machine contract."""

from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request


class OcAppError(RuntimeError):
    pass


ROUTES = {
    "activity/activity-beat": ("POST", "/v1/runner/heartbeat"),
    "work-execution/next-work": ("POST", "/v1/runner/claims"),
    "work-execution/card-context": ("GET", "/v1/runner/context"),
    "work-execution/block-card": ("POST", "/v1/runner/block"),
    "work-execution/complete-card": ("POST", "/v1/runner/complete"),
    "hands/create-managed-session": ("POST", "/v1/runner/hands/sessions"),
    "hands/managed-session-get": ("GET", "/v1/runner/hands/session"),
    "hands/interrupt-managed-session": ("POST", "/v1/runner/hands/interrupt"),
    "hands/archive-managed-session": ("POST", "/v1/runner/hands/archive"),
    "hands/release-binding": ("POST", "/v1/runner/hands/release"),
    "work-execution/create-orchestration": ("POST", "/v1/runner/execution/orchestrations"),
    "work-execution/orchestration-get": ("GET", "/v1/runner/execution/orchestration"),
    "work-execution/append-orchestration-step": ("POST", "/v1/runner/execution/orchestration/steps"),
    "work-execution/close-orchestration": ("POST", "/v1/runner/execution/orchestration/close"),
}


def _key(ref: str, arguments: dict) -> str:
    if ref == "work-execution/next-work":
        value = "claim:" + str(arguments.get("runner_id") or "")
    elif ref in {"hands/create-managed-session", "work-execution/create-orchestration"}:
        value = "runtime-create:" + str(arguments.get("idempotency_key") or "")
    elif ref == "work-execution/append-orchestration-step":
        value = "runtime-step:%s:%s" % (
            arguments.get("orchestration_id") or "", arguments.get("step_key") or "",
        )
    elif ref == "work-execution/close-orchestration":
        value = "runtime-close:%s:%s:%s" % (
            arguments.get("orchestration_id") or "", arguments.get("outcome") or "",
            arguments.get("expected_revision") or "",
        )
    elif ref in {
        "hands/interrupt-managed-session", "hands/archive-managed-session",
        "hands/release-binding",
    }:
        value = "runtime-control:%s:%s:%s" % (
            ref.rsplit("/", 1)[-1], arguments.get("binding_id") or "",
            arguments.get("expected_revision") or "",
        )
    else:
        value = ":".join((ref.rsplit("/", 1)[-1], str(arguments.get("runner_id") or ""),
                          str(arguments.get("run_id") or ""), str(arguments.get("board") or ""),
                          str(arguments.get("card_id") or ""), str(arguments.get("request_id") or "")))
    if len(value.encode("utf-8")) <= 128:
        return value
    operation = ref.rsplit("/", 1)[-1][:32]
    return operation + ":sha256:" + hashlib.sha256(value.encode("utf-8")).hexdigest()


class OcAppClient:
    def __init__(self, base_url: str, token: str | None, *, timeout: int = 30) -> None:
        self.base_url, self.token, self.timeout = base_url.rstrip("/"), token, timeout

    def clone(self, _suffix: str = "worker") -> "OcAppClient":
        return type(self)(self.base_url, self.token, timeout=self.timeout)

    def call(self, ref: str, arguments: dict | None = None) -> dict:
        try:
            method, path = ROUTES[ref]
        except KeyError:
            raise OcAppError(f"Runner REST contract has no operation: {ref}") from None
        values = dict(arguments or {})
        headers = {"Accept": "application/json"}
        if self.token: headers["Authorization"] = "Bearer " + self.token
        body = None
        if method == "GET":
            path += "?" + urllib.parse.urlencode({key: str(value).lower() if isinstance(value, bool) else value
                                                   for key, value in values.items()})
        else:
            body = json.dumps(values, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
            headers["Content-Type"] = "application/json"
            # Heartbeat is server-timestamped last-writer-wins telemetry. It
            # must reach the Activity owner on every call instead of replaying
            # a cached business response.
            if ref != "activity/activity-beat":
                headers["Idempotency-Key"] = _key(ref, values)
        last: Exception | None = None
        for attempt in range(2):
            try:
                request = urllib.request.Request(self.base_url + path, data=body, method=method, headers=headers)
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    value = json.loads(response.read() or b"{}")
                if not isinstance(value, dict): raise OcAppError("OC App returned a non-object")
                return value
            except urllib.error.HTTPError as error:
                try: problem = json.loads(error.read() or b"{}")
                except json.JSONDecodeError: problem = {}
                raise OcAppError(f"OC App HTTP {error.code}: {problem.get('error') or problem.get('detail') or 'request failed'}") from error
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as error:
                last = error
                if attempt == 0:
                    time.sleep(0.25); continue
        raise OcAppError(f"OC App transport failed: {last}")


__all__ = ["OcAppClient", "OcAppError", "ROUTES"]
