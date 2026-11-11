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
        self.assertEqual(body["software"]["state"], "unavailable")
        self.assertEqual(body["direct_mcp"]["endpoint"], "https://my-oc.example/mcp")
        self.assertEqual(body["direct_mcp"]["clients"][0]["add_command"],
                         "codex mcp add oc --url https://my-oc.example/mcp")
        self.assertEqual(body["direct_mcp"]["clients"][0]["login_command"],
                         "codex mcp login oc")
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
            self.assertEqual(setup_contract("https://my-oc.example", catalog)["software"]["state"], "unavailable")
            publish("lib/distribution/client/enrollment.py")
            value = setup_contract("https://my-oc.example", catalog)
            self.assertEqual(value["software"]["state"], "available")
            self.assertTrue(value["platforms"][0]["enrollment_command"].endswith("enroll --agent mcp"))
            self.assertNotIn("--managed", value["platforms"][0]["enrollment_command"])
            (root / "client.tar.gz").write_bytes(b"changed")
            self.assertEqual(setup_contract("https://my-oc.example", catalog)["software"]["state"], "unavailable")


if __name__ == "__main__":
    unittest.main()
