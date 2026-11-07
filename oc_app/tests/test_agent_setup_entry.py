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

from contexture import Principal
from distribution.bundle.service import ReleaseCatalog
from distribution.bundle.setup import setup_contract
from oc_app.http_api.account import AccountHttpApplication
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
        with mock.patch.dict(os.environ, {"OC_APP_PUBLIC_URL": "https://my-oc.example", "OC_RUNTIME_PUBLIC_URL": ""}):
            status, body = asyncio.run(request(application, "/api/setup"))
        self.assertEqual(status, 200)
        self.assertEqual(body["schema_version"], "oc.agent-setup/1")
        self.assertEqual(body["oc_origin"], "https://my-oc.example")
        self.assertEqual(body["software"]["state"], "unavailable")
        self.assertEqual(body["provider"]["state"], "unavailable")
        self.assertEqual(path_owner("/api/setup"), "distribution")
        entries = {entry.path: entry.auth for entry in public_surface()}
        self.assertEqual(entries["/api/setup"], "anonymous")
        self.assertEqual(entries["/v1/account/enrollment-metadata"], "bearer")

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
            self.assertEqual(setup_contract("https://my-oc.example", "", catalog)["software"]["state"], "unavailable")
            publish("lib/distribution/client/enrollment.py")
            value = setup_contract("https://my-oc.example", "https://execution.example/runtime", catalog)
            self.assertEqual(value["software"]["state"], "available")
            self.assertEqual(value["provider"]["server_url"], "https://execution.example/runtime")
            self.assertIn("--mcp-only", value["platforms"][0]["enrollment_command"])
            self.assertNotIn("--managed", value["platforms"][0]["enrollment_command"])
            (root / "client.tar.gz").write_bytes(b"changed")
            self.assertEqual(setup_contract("https://my-oc.example", "", catalog)["software"]["state"], "unavailable")

    def test_current_client_metadata_does_not_accept_another_machine_or_human_session(self):
        principal = Principal(subject="owner", scopes=frozenset({"client:manage"}),
                              claims={"credential_kind": "client", "hand": "device-one"})
        async def authenticate(_request):
            return principal
        api = mock.Mock()
        api.get_account.return_value = {"status": "active", "effective_permissions": []}
        api.list_credentials.return_value = [
            {"kind": "client", "label": "other", "machine_ref": "machine://other", "revoked": False},
            {"kind": "client", "label": "device-one", "machine_ref": "machine://one", "revoked": False},
        ]
        application = AccountHttpApplication(authenticate, api)
        with mock.patch.dict(os.environ, {"OC_RUNTIME_PUBLIC_URL": "https://execution.example/runtime"}):
            status, body = asyncio.run(request(application, "/v1/account/enrollment-metadata"))
        self.assertEqual(status, 200)
        self.assertEqual(body["identity"], {"principal_ref": "principal://owner", "machine_ref": "machine://one", "admitted": True})
        self.assertEqual(body["provider"]["server_url"], "https://execution.example/runtime")
        principal = Principal(subject="owner", scopes=frozenset(), claims={"credential_kind": "account_session"})
        status, _ = asyncio.run(request(application, "/v1/account/enrollment-metadata"))
        self.assertEqual(status, 403)
        principal = Principal(subject="owner", scopes=frozenset({"client:manage"}),
                              claims={"credential_kind": "client", "hand": "missing"})
        status, _ = asyncio.run(request(application, "/v1/account/enrollment-metadata"))
        self.assertEqual(status, 409)


if __name__ == "__main__":
    unittest.main()
