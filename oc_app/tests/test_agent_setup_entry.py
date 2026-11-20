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

from distribution.bundle.service import ReleaseCatalog
from distribution.bundle.setup import setup_contract
from oc_app.http_api.application import path_owner
from oc_app.http_api.distribution import DistributionHttpApplication
from oc_app.http_api.public_surface import public_surface
from oc_app.modules.distribution.adapters.releases import PrebuiltReleaseCatalog, ShellLauncherRenderer
from oc_app.modules.distribution.application.service import DistributionApplication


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
        api = DistributionApplication(None, ShellLauncherRenderer(), None)
        application = DistributionHttpApplication(authenticate, api)
        with mock.patch.dict(os.environ, {"OC_APP_PUBLIC_URL": "https://my-oc.example"}):
            status, body = asyncio.run(request(application, "/api/setup"))
        self.assertEqual(status, 200)
        self.assertEqual(body["schema_version"], "oc.agent-setup/2")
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
        # An OC without the optional command-line Client is complete: it says
        # so, and offers no path made of nulls.
        self.assertEqual(body["software"]["state"], "not_offered")
        self.assertIs(body["software"]["optional"], True)
        self.assertIn("direct_mcp", body["software"]["reason"])
        self.assertEqual(body["platforms"], [])
        self.assertTrue(all("enroll_command" not in agent for agent in body["agents"]))

        def nulls(value, path="$"):
            if isinstance(value, dict):
                for key, item in value.items():
                    yield from nulls(item, f"{path}.{key}")
            elif isinstance(value, list):
                for index, item in enumerate(value):
                    yield from nulls(item, f"{path}[{index}]")
            elif value is None and path != "$.software.version":
                yield path
        connecting = {key: body[key] for key in ("connect", "direct_mcp", "software", "platforms", "agents")}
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

    def test_available_release_requires_verified_current_client_module(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            def publish(name):
                stream = io.BytesIO()
                with tarfile.open(fileobj=stream, mode="w:gz") as archive:
                    info = tarfile.TarInfo(name)
                    info.size = 7
                    archive.addfile(info, io.BytesIO(b"fixture"))
                data = stream.getvalue()
                (root / "client.tar.gz").write_bytes(data)
                (root / "client.manifest.json").write_text(json.dumps({
                    "component": "client", "tar": "client.tar.gz", "version": "0.3.0",
                    "tar_digest": "sha256:" + hashlib.sha256(data).hexdigest(),
                }))
            publish("distribution/client/old.py")
            catalog = ReleaseCatalog(root)
            stale = setup_contract("https://my-oc.example", catalog)
            self.assertEqual(stale["software"]["state"], "unavailable")
            self.assertEqual(stale["platforms"], [])
            self.assertIn("direct_mcp", stale["software"]["reason"])
            publish("lib/distribution/client/enrollment.py")
            value = setup_contract("https://my-oc.example", catalog)
            self.assertEqual(value["software"]["state"], "available")
            self.assertEqual([row["platform"] for row in value["platforms"]], ["linux", "macos", "windows"])
            self.assertEqual(value["agents"][0]["enroll_command"], "oc enroll --agent claude")
            # Even with the optional Client published, direct MCP stays the way to connect.
            self.assertEqual(value["connect"]["preferred"], "direct_mcp")
            self.assertTrue(value["platforms"][0]["enrollment_command"].endswith("enroll --agent mcp"))
            self.assertNotIn("--managed", value["platforms"][0]["enrollment_command"])
            (root / "client.tar.gz").write_bytes(b"changed")
            self.assertEqual(setup_contract("https://my-oc.example", catalog)["software"]["state"], "unavailable")


if __name__ == "__main__":
    unittest.main()
