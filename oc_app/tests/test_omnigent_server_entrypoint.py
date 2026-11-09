"""Bounded Omnigent startup dependency tests."""

import unittest

from hands.providers.omnigent.oc_server_entrypoint import discovery_url, wait_for_oidc


class Response:
    status = 200

    def __init__(self, body: bytes):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self, maximum: int) -> bytes:
        return self.body[:maximum]


class OmnigentServerEntrypointTests(unittest.TestCase):
    def test_discovery_url_is_internal_and_exact(self):
        self.assertEqual(
            discovery_url({"OMNIGENT_OIDC_INTERNAL_BASE_URL": "http://oc-app:8932/"}),
            "http://oc-app:8932/v1/oidc/.well-known/openid-configuration",
        )
        self.assertEqual(discovery_url({}), "")

    def test_transient_failure_then_valid_document(self):
        values = iter((OSError("not ready"), Response(b'{"issuer":"https://oc.test/v1/oidc"}')))
        moments = iter((0.0, 0.0, 0.1))

        def opened(*_args, **_kwargs):
            value = next(values)
            if isinstance(value, BaseException):
                raise value
            return value

        wait_for_oidc(
            "http://oc-app:8932/v1/oidc/.well-known/openid-configuration",
            timeout=10,
            open_url=opened,
            clock=lambda: next(moments),
            sleep=lambda _seconds: None,
        )

    def test_invalid_document_times_out(self):
        moments = iter((0.0, 1.0))
        with self.assertRaises(TimeoutError):
            wait_for_oidc(
                "http://oc-app:8932/v1/oidc/.well-known/openid-configuration",
                timeout=1,
                open_url=lambda *_args, **_kwargs: Response(b"{}"),
                clock=lambda: next(moments),
                sleep=lambda _seconds: None,
            )


if __name__ == "__main__":
    unittest.main()
