"""Exercise the one-shot Personal browser setup over real loopback HTTP."""

from __future__ import annotations

import re
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from deployment.browser_onboarding import (
    BrowserOnboardingUnavailable,
    collect_model_provider_in_browser,
)


def main() -> int:
    failures: list[Exception] = []
    worker: threading.Thread | None = None
    api_key = "browser-fixture-key-do-not-echo"

    def open_browser(url: str) -> bool:
        nonlocal worker

        def submit() -> None:
            try:
                get_response = urllib.request.urlopen(url, timeout=5)
                page = get_response.read().decode("utf-8")
                assert get_response.status == 200
                assert get_response.headers["Cache-Control"] == "no-store"
                assert get_response.headers["Referrer-Policy"] == "same-origin"
                assert "default-src 'none'" in get_response.headers["Content-Security-Policy"]
                assert api_key not in page
                cookie = get_response.headers["Set-Cookie"].split(";", 1)[0]
                match = re.search(r'name="csrf" value="([A-Za-z0-9_-]+)"', page)
                assert match is not None
                origin = "http://" + urllib.parse.urlsplit(url).netloc

                def request(values: dict[str, str]) -> urllib.request.Request:
                    payload = urllib.parse.urlencode(values).encode("utf-8")
                    return urllib.request.Request(
                        url,
                        data=payload,
                        headers={
                            "Content-Type": "application/x-www-form-urlencoded",
                            "Cookie": cookie,
                            "Origin": origin,
                        },
                        method="POST",
                    )

                invalid = {
                    "csrf": match.group(1),
                    "endpoint": "https://models.example.test/v1",
                    "model": "fixture-embedding",
                    "dimension": "0",
                    "api_key": api_key,
                }
                try:
                    urllib.request.urlopen(request(invalid), timeout=5)
                except urllib.error.HTTPError as error:
                    invalid_page = error.read().decode("utf-8")
                    assert error.code == 422
                    assert "Check all four values" in invalid_page
                    assert api_key not in invalid_page
                else:
                    raise AssertionError("invalid browser model input was accepted")

                valid = {**invalid, "dimension": "1024"}
                saved = urllib.request.urlopen(request(valid), timeout=5)
                success_page = saved.read().decode("utf-8")
                assert saved.status == 200
                assert "Model access saved" in success_page
                assert api_key not in success_page
            except (AssertionError, KeyError, OSError, RuntimeError, ValueError) as error:
                failures.append(error)

        worker = threading.Thread(target=submit, name="browser-onboarding-fixture")
        worker.start()
        return True

    result = collect_model_provider_in_browser(
        open_browser=open_browser,
        timeout_seconds=30,
    )
    assert worker is not None
    worker.join(timeout=5)
    assert not worker.is_alive()
    if failures:
        raise failures[0]
    assert result == {
        "endpoint": "https://models.example.test/v1",
        "api_key": api_key,
        "model": "fixture-embedding",
        "dimension": "1024",
    }
    try:
        collect_model_provider_in_browser(
            open_browser=lambda url: False,
            timeout_seconds=30,
        )
    except BrowserOnboardingUnavailable:
        pass
    else:
        raise AssertionError("missing browser did not select terminal fallback")
    print("ContextOctopus browser onboarding: loopback, redaction and fallback pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
