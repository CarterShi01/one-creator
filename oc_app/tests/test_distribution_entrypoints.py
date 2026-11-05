"""Exercise real Distribution ASGI routes and Windows renderer, without a host."""
import asyncio
import os
import unittest
from unittest.mock import patch

from oc_app.http_api.distribution import DistributionHttpApplication
from oc_app.modules.distribution.adapters.releases import ShellLauncherRenderer
from oc_app.modules.distribution.application.service import DistributionApplication


class WindowsEntrypointTests(unittest.TestCase):
    def setUp(self):
        self.api = DistributionApplication(None, ShellLauncherRenderer(), None)
        async def authenticate(_):
            raise AssertionError("public bootstrap must not issue or verify credentials")
        self.http = DistributionHttpApplication(authenticate, self.api)

    def request(self, path, query=b"", method="GET"):
        messages = []
        async def send(value):
            messages.append(value)
        async def receive():
            raise AssertionError("bootstrap must not read a body")
        with patch.dict(os.environ, {"OC_APP_PUBLIC_URL": "https://entry.example"}):
            asyncio.run(self.http({"method": method, "path": path,
                "query_string": query, "headers": []}, receive, send))
        return messages[0], messages[1]["body"]

    def assert_agent(self, body, agent):
        self.assertIn(f'$script:DefaultAgent = "{agent}"'.encode(), body)
        self.assertNotIn(b"__OC_", body)
        self.assertIn(b"wsl.exe", body)

    def test_product_callers_default_mcp_and_explicit_adapters(self):
        renderer = ShellLauncherRenderer()
        self.assert_agent(renderer.render_windows("https://entry.example"), "mcp")
        self.assert_agent(self.api.windows_launcher("https://entry.example").body, "mcp")
        for agent in ("mcp", "claude", "codex"):
            self.assert_agent(self.api.windows_launcher("https://entry.example", agent).body, agent)

    def test_generic_and_named_http_routes(self):
        for prefix in ("", "/v1/bootstrap"):
            for name, agent in (("oc", "mcp"), ("oc-mcp", "mcp"), ("oc-codex", "codex")):
                path = f"{prefix}/{name}.ps1"
                start, body = self.request(path)
                self.assertEqual(start["status"], 200)
                self.assert_agent(body, agent)
                head, empty = self.request(path, method="HEAD")
                self.assertEqual(head, start)
                self.assertEqual(empty, b"")
            for agent in ("claude", "codex", "mcp"):
                _, body = self.request(prefix + "/oc.ps1", f"agent={agent}".encode())
                self.assert_agent(body, agent)
                # Follow the script's actual self-download URL, not just its default marker.
                line = next(s for s in body.decode().splitlines() if s.startswith("$script:OcSourceUrl ="))
                from urllib.parse import urlsplit
                url = urlsplit(line.split('"')[1])
                _, downloaded = self.request(url.path, url.query.encode())
                self.assert_agent(downloaded, agent)

    def test_invalid_agent_is_rejected(self):
        for query in (b"agent=hermes", b"agent=claude&agent=mcp"):
            start, _ = self.request("/oc.ps1", query)
            self.assertEqual(start["status"], 422)

    def test_setup_keeps_explicit_claude_selection(self):
        _, body = self.request("/setup")
        self.assertIn(b"/oc.ps1?agent=claude", body)
        self.assertIn(b"/oc-codex.ps1", body)
        self.assertIn(b"/oc-mcp.ps1", body)


if __name__ == "__main__":
    unittest.main()