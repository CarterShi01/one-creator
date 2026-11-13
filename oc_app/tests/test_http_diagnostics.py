"""HTTP request IDs remain content-free and isolated between concurrent calls."""

import asyncio
import logging
import unittest
from uuid import UUID, uuid4

from oc_app.platform.http.diagnostics import request_id, trace_request
from oc_app.platform.invocation.context import InvocationContext, InvocationSource


class HttpDiagnosticsTests(unittest.IsolatedAsyncioTestCase):
    async def invoke(self, headers=(), *, fail=False):
        messages = []
        seen = []

        async def handler(scope, receive, send):
            seen.append((request_id.get(), scope["oc.request_id"]))
            invocation = InvocationContext(
                principal_id="viewer", actor_ref="principal://viewer",
                source=InvocationSource.REST,
            )
            self.assertEqual(invocation.request_id, request_id.get())
            seen.append(await asyncio.to_thread(request_id.get))
            await asyncio.sleep(0)
            if fail:
                raise RuntimeError("private content")
            await send({"type": "http.response.start", "status": 422,
                        "headers": [(b"x-request-id", b"stale")]})
            await send({"type": "http.response.body", "body": b"private"})

        async def send(message):
            messages.append(message)

        scope = {"type": "http", "method": "POST", "path": "/v1/private",
                 "headers": headers, "query_string": b"input=private"}
        await trace_request(scope, None, send, handler)
        return messages, seen

    async def test_round_trip_and_thread_context(self):
        identifier = str(uuid4()).upper()
        with self.assertLogs("oc.http.requests", logging.INFO) as logs:
            messages, seen = await self.invoke([(b"x-request-id", identifier.encode())])
        self.assertEqual(messages[0]["headers"], [(b"x-request-id", identifier.encode())])
        self.assertEqual(seen, [(identifier, identifier), identifier])
        self.assertIn(identifier, logs.output[0])
        self.assertIn("status=422", logs.output[0])
        self.assertNotIn("private", logs.output[0])
        self.assertIsNone(request_id.get())

    async def test_unscoped_invocations_still_require_an_explicit_request_id(self):
        with self.assertRaisesRegex(ValueError, "request_id is required"):
            InvocationContext(principal_id="viewer", actor_ref="principal://viewer",
                              source=InvocationSource.SYSTEM)

    async def test_invalid_missing_duplicate_ids_are_replaced(self):
        for headers in [(), [(b"x-request-id", b"private\r\nfake")],
                        [(b"x-request-id", str(uuid4()).encode())] * 2]:
            messages, _ = await self.invoke(headers)
            identifier = dict(messages[0]["headers"])[b"x-request-id"].decode()
            self.assertEqual(str(UUID(identifier)), identifier)

    async def test_concurrent_requests_and_exception_cleanup(self):
        identifiers = [str(uuid4()), str(uuid4())]
        results = await asyncio.gather(*[
            self.invoke([(b"x-request-id", identifier.encode())])
            for identifier in identifiers
        ])
        self.assertEqual([seen[1] for _, seen in results], identifiers)
        with self.assertLogs("oc.http.requests", logging.INFO) as logs:
            with self.assertRaises(RuntimeError):
                await self.invoke(fail=True)
        self.assertIn("status=500", logs.output[0])
        self.assertNotIn("private", logs.output[0])
        self.assertIsNone(request_id.get())


class ServiceHostDiagnosticsTests(unittest.IsolatedAsyncioTestCase):
    async def invoke(self, *, reject=False, fail=False):
        from types import SimpleNamespace
        from starlette.responses import JSONResponse
        from oc_app.hosts.service.application import ServiceHost
        from oc_app.platform.http import send_json

        identifier = str(uuid4())
        messages = []
        seen = []

        async def security(request, is_post):
            return JSONResponse({"error": "forbidden"}, status_code=403) if reject else None

        async def http(scope, receive, send):
            seen.append(request_id.get())
            if fail:
                raise RuntimeError("private")
            await send_json(send, 404, {"error": "not_found"})
            return True

        async def send(message):
            messages.append(message)

        host = ServiceHost(
            compiled=None, server=None, mcp=None, authenticate=None,
            http=SimpleNamespace(try_handle=http),
            security=SimpleNamespace(validate_request=security),
        )
        scope = {"type": "http", "method": "GET", "path": "/v1/unknown",
                 "headers": [(b"x-request-id", identifier.encode())],
                 "query_string": b"", "scheme": "http"}
        if fail:
            with self.assertRaises(RuntimeError):
                await host(scope, None, send)
        else:
            await host(scope, None, send)
        self.assertEqual(dict(messages[0]["headers"])[b"x-request-id"], identifier.encode())
        self.assertIsNone(request_id.get())
        return messages, seen, identifier

    async def test_real_host_wraps_routing(self):
        messages, seen, identifier = await self.invoke()
        self.assertEqual(messages[0]["status"], 404)
        self.assertEqual(seen, [identifier])

    async def test_security_rejection_and_uncaught_failure_keep_the_request_id(self):
        messages, seen, _ = await self.invoke(reject=True)
        self.assertEqual(messages[0]["status"], 403)
        self.assertEqual(seen, [])
        messages, _, _ = await self.invoke(fail=True)
        self.assertEqual(messages[0]["status"], 500)
        self.assertNotIn(b"private", messages[1]["body"])


if __name__ == "__main__":
    unittest.main()
