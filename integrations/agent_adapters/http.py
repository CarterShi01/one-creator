"""Small bounded HTTP effect boundary shared by optional notification adapters."""
from __future__ import annotations

import json
import urllib.error
import urllib.request


MAXIMUM_RESPONSE = 1024 * 1024


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, file, code, message, headers, new_url):
        return None


class JsonTransport:
    def __init__(self, *, timeout: float = 8.0, opener=None) -> None:
        if not 0 < timeout <= 30:
            raise ValueError("invalid notification HTTP timeout")
        self.timeout = timeout
        self.opener = opener or urllib.request.build_opener(NoRedirect())

    def post(self, url: str, *, headers: dict[str, str], body: bytes) -> tuple[int, dict]:
        request = urllib.request.Request(url, data=body, method="POST", headers=headers)
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                status = int(response.status)
                raw = response.read(MAXIMUM_RESPONSE + 1)
        except urllib.error.HTTPError as error:
            status = int(error.code)
            raw = error.read(MAXIMUM_RESPONSE + 1)
        if len(raw) > MAXIMUM_RESPONSE:
            raise RuntimeError("notification provider response is too large")
        try:
            value = json.loads(raw or b"{}")
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise RuntimeError("notification provider returned invalid JSON") from error
        if not isinstance(value, dict):
            raise RuntimeError("notification provider returned a non-object response")
        return status, value


__all__ = ["JsonTransport"]
