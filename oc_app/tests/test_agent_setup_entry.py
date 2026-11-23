import asyncio
import hashlib
import io
import json
import os
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest import mock
from unittest.mock import patch

from distribution.bundle.service import ReleaseCatalog
from distribution.bundle.setup import setup_contract
from oc_app.http_api.application import path_owner
from oc_app.http_api.distribution import DistributionHttpApplication
from oc_app.http_api.public_surface import public_surface
from oc_app.modules.system.distribution.adapters.releases import PrebuiltReleaseCatalog, ShellLauncherRenderer
from oc_app.modules.system.distribution.application.service import DistributionApplication


async def request(application, path):
    messages = []
    async def receive():
        raise AssertionError("Setup metadata must not read a body")
    async def send(value):
        messages.append(value)
    await application({"type": "http", "method": "GET", "path": path, "headers": []}, receive, send)
    return messages[0]["status"], json.loads(messages[1]["body"])


class SetupEntryTests(unittest.TestCase):
    def test_actual_anonymous_app_route_matches_generated_gateway_and_has_no_credentials(self):
        async def authenticate(_request):
            raise AssertionError("Public setup must not authenticate a user")
        api = DistributionApplication(None, ShellLauncherRenderer())
        application = DistributionHttpApplication(authenticate, api)
        with mock.patch.dict(os.environ, {"OC_APP_PUBLIC_URL": "https://my-oc.example"}):
            status, body = asyncio.run(request(application, "/api/setup"))
        self.assertEqual(status, 200)
        self.assertEqual(body["schema_version"], "oc.agent-setup/3")
        self.assertEqual(body["oc_origin"], "https://my-oc.example")
        # Connecting is one MCP endpoint and one browser consent, said first.
        self.assertEqual(list(body)[:7], ["schema_version", "product", "oc_origin", "setup_url",
                                          "contract_url", "connect", "direct_mcp"])
        self.assertEqual(body["connect"]["preferred"], "direct_mcp")
        self.assertEqual(len(body["connect"]["steps"]), 3)
        self.assertIn("https://my-oc.example/mcp", body["connect"]["steps"][0])
        self.assertIn("work/claim/register-agent", body["connect"]["steps"][2])
        self.assertIn("OC Client", body["connect"]["not_needed"])
        self.assertIs(body["direct_mcp"]["preferred"], True)
        self.assertEqual(body["direct_mcp"]["endpoint"], "https://my-oc.example/mcp")
        clients = {client["id"]: client for client in body["direct_mcp"]["clients"]}
        self.assertEqual(clients["claude"]["add_command"],
                         "claude mcp add --transport http oc https://my-oc.example/mcp")
        self.assertEqual(clients["codex"]["add_command"],
                         "codex mcp add oc --url https://my-oc.example/mcp")
        self.assertEqual(clients["codex"]["login_command"], "codex mcp login oc")
        self.assertEqual(body["direct_mcp"]["after_connect"]["tool"], "work/claim/register-agent")
        self.assertEqual(body["direct_mcp"]["after_connect"]["tool"], body["dispatch"]["tools"]["register"])
        # The pages render these as they are (06-F7): the lines, the next step,
        # and the one sentence for any other MCP Agent.
        self.assertEqual(clients["codex"]["lines"],
                         ["codex mcp add oc --url https://my-oc.example/mcp", "codex mcp login oc"])
        self.assertIn("/mcp", clients["claude"]["then"])
        self.assertIn("https://my-oc.example/mcp", body["direct_mcp"]["instruction"])
        self.assertIn("work/claim/register-agent", body["direct_mcp"]["instruction"])
        # The optional command-line Client's fields were declared not needed and are gone.
        for retired in ("software", "platforms", "authorization"):
            self.assertNotIn(retired, body)
        self.assertTrue(all("enroll_command" not in agent for agent in body["agents"]))

        def nulls(value, path="$"):
            if isinstance(value, dict):
                for key, item in value.items():
                    yield from nulls(item, f"{path}.{key}")
            elif isinstance(value, list):
                for index, item in enumerate(value):
                    yield from nulls(item, f"{path}[{index}]")
            elif value is None:
                yield path
        connecting = {key: body[key] for key in ("connect", "direct_mcp", "agents")}
        self.assertEqual(list(nulls(connecting)), [])
        guide = api.setup_guide("https://my-oc.example").body.decode("utf-8")
        self.assertIn("一个 MCP 地址，一次浏览器同意", guide)
        self.assertIn("claude mcp add --transport http oc https://my-oc.example/mcp", guide)
        self.assertIn("work/claim/register-agent", guide)
        self.assertLess(guide.index("claude mcp add"), guide.index("领取任务"))
        self.assertIn("不要为 OC 创建定时任务", guide)
        self.assertNotRegex(guide, "最强唤醒方式|notified|按能力分档")
        self.assertNotIn("oc enroll", guide)
        self.assertNotIn("尚未发布", guide)
        self.assertNotIn("provider", body)
        self.assertEqual(path_owner("/api/setup"), "distribution")
        entries = {entry.path: entry.auth for entry in public_surface()}
        self.assertEqual(entries["/api/setup"], "anonymous")

    def test_old_installer_addresses_redirect_to_the_one_entrance(self):
        api = DistributionApplication(None, ShellLauncherRenderer())
        from oc_app.http_api.distribution import DistributionHttpApplication

        async def get(path, query=b""):
            sent = []

            async def send(message):
                sent.append(message)
            app = DistributionHttpApplication(None, api)
            await app({"type": "http", "method": "GET", "path": path, "query_string": query,
                       "headers": [(b"host", b"my-oc.example")]}, None, send)
            headers = dict(sent[0].get("headers") or [])
            return sent[0]["status"], headers.get(b"location", b"").decode()

        with patch.dict(os.environ, {"OC_APP_PUBLIC_URL": "https://my-oc.example"}):
            for old, new in (("/oc-codex.ps1", "/oc.ps1?agent=codex"),
                             ("/v1/bootstrap/oc-codex.ps1", "/oc.ps1?agent=codex"),
                             ("/oc-mcp.ps1", "/oc.ps1?agent=mcp"),
                             ("/v1/bootstrap/oc-mcp.ps1", "/oc.ps1?agent=mcp"),
                             ("/v1/bootstrap/oc", "/oc")):
                self.assertEqual(asyncio.run(get(old)), (308, "https://my-oc.example" + new), old)
            self.assertEqual(asyncio.run(get("/v1/bootstrap/oc.ps1", b"agent=claude")),
                             (308, "https://my-oc.example/oc.ps1?agent=claude"))
            status, _ = asyncio.run(get("/oc.ps1", b"agent=codex"))
            self.assertEqual(status, 200)
        windows = api.windows_launcher("https://my-oc.example", "codex").body
        self.assertIn(b"https://my-oc.example/oc.ps1?agent=codex", windows)
        self.assertNotIn(b"/v1/bootstrap/", windows)


if __name__ == "__main__":
    unittest.main()
