"""Opt-in real Python private owners -> Node official sharing -> private import."""

from __future__ import annotations

import gc
import hashlib
import json
import os
from pathlib import Path
import queue
import shutil
import subprocess
import tempfile
import threading
import unittest
from uuid import uuid4

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from oc_app.modules.account.adapters.sharing_client import SignedSharingClient
from oc_app.modules.account.adapters.sharing_store import SharingRepository
from oc_app.modules.account.application.sharing import AccountSharing
from oc_app.modules.account.api.sharing import SharingTransportError
from oc_app.modules.account.domain.sharing import SharingActor, utc_now
from oc_app.modules.project.application.portability import ProjectPortability
from oc_app.tests.check_space import Space
from oc_app.tests.test_account_sharing import Catalog


ROOT = Path(__file__).resolve().parents[2]
ENABLED = os.environ.get("OC_SHARING_CENTER_INTEGRATION") == "1"


class SharingCenterFixture:
    IDENTITY_OVERRIDES = {}

    @classmethod
    def setUpClass(cls):
        if shutil.which("node") is None:
            raise RuntimeError("Node is required for the explicitly enabled sharing integration test")
        base = ROOT / ".gen" / "sharing-center-integration"
        base.mkdir(parents=True, exist_ok=True)
        cls.temp = tempfile.TemporaryDirectory(prefix="run-", dir=str(base))
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name).resolve()
        cls.keys = {"sender": Ed25519PrivateKey.generate(), "recipient": Ed25519PrivateKey.generate()}
        fixture = {"root": str(cls.root / "center")}
        for name, key in cls.keys.items():
            fixture[name] = {
                "id": f"python_{name}",
                "publicKeyPem": key.public_key().public_bytes(
                    serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo,
                ).decode("ascii"),
                **cls.IDENTITY_OVERRIDES.get(name, {}),
            }
        cls.stderr = (cls.root / "center.stderr").open("w+", encoding="utf-8")
        cls.addClassCleanup(cls.stderr.close)
        cls.process = subprocess.Popen(
            ["node", str(ROOT / "official" / "identity" / "tests" / "support"
                         / "sharing-python-center.mjs"),
             json.dumps(fixture)],
            cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=cls.stderr,
            text=True, encoding="utf-8", bufsize=1,
        )
        cls.addClassCleanup(cls.stop_center)
        ready = queue.Queue()
        threading.Thread(target=lambda: ready.put(cls.process.stdout.readline()), daemon=True).start()
        try:
            line = ready.get(timeout=20)
        except queue.Empty as error:
            raise RuntimeError("Official sharing fixture did not become ready in 20s") from error
        if not line:
            cls.stderr.flush()
            cls.stderr.seek(0)
            raise RuntimeError("Official sharing fixture failed: " + cls.stderr.read(4096))
        cls.connection = json.loads(line)

    @classmethod
    def stop_center(cls):
        if cls.process.stdin is not None and not cls.process.stdin.closed:
            cls.process.stdin.close()
        try:
            cls.process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            cls.process.terminate()
            cls.process.wait(timeout=10)
        if cls.process.stdout is not None:
            cls.process.stdout.close()

    def setUp(self):
        self.private_root = self.root / ("private-" + uuid4().hex)
        self.private_root.mkdir()
        self.spaces = {}
        self.services = {}
        self.clients = {}
        for name in ("sender", "recipient"):
            directory = self.private_root / name
            directory.mkdir()
            space = Space(directory)
            identity = self.connection[name]
            client = SignedSharingClient(
                origin=self.connection["origin"], instance_id=identity["instance_id"],
                account={
                    "owner_id": identity["account_id"], "issuer": identity["issuer"],
                    "subject": identity["subject"], "email": identity["email"],
                    "display_name": identity["display_name"],
                },
                signer=self.keys[name].sign, allow_loopback=True,
            )
            port = ProjectPortability(
                projects=space.projects, folder=space.space.folder, clock=utc_now,
                resolve_types=lambda names: {
                    "complete": not names, "required_roles": [], "unresolved_types": names,
                },
            )
            actor = SharingActor(
                "principal://founder", interactive=True,
                identity_links=((identity["issuer"], identity["subject"]),),
            )
            service = AccountSharing(
                repository=SharingRepository(factory=space.repository.factory),
                actor=lambda value=actor: value, projects=port, team=port, catalog=Catalog(),
                client=lambda value=client: value, clock=utc_now,
            )
            self.spaces[name] = space
            self.clients[name] = client
            self.services[name] = service
        self.spaces["sender"].project("demo")
        self.spaces["sender"].projects.write_resource(
            "project://demo", ref="notes/for-friend.md", body="A private original.",
        )

    def tearDown(self):
        for space in self.spaces.values():
            space.repository.factory.close_pooled()
        gc.collect()

    def draft(self, body="Reviewed by the person."):
        return self.services["sender"].create_draft(
            "project://demo", recipients=[self.connection["recipient"]["account_id"]],
            subject="分享给朋友 · verified round trip", body=body,
        )["draft"]

    def send(self, draft):
        return self.services["sender"].send_draft(
            draft["id"], draft["revision"], draft["attachments"][0]["digest"],
        )

    def center_snapshot(self):
        center = self.root / "center"
        return {
            str(path.relative_to(center)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in center.rglob("*") if path.is_file()
        }


@unittest.skipUnless(ENABLED, "Set OC_SHARING_CENTER_INTEGRATION=1 after building official/identity.")
class SharingCenterIntegrationTests(SharingCenterFixture, unittest.TestCase):
    def test_prepare_edit_send_receive_and_import_use_real_owners_and_center(self):
        before = self.center_snapshot()
        draft = self.draft("Unsent private review text.")
        draft = self.services["sender"].edit_draft_file(
            draft["id"], draft["revision"], "notes/for-friend.md", "Edited attachment copy.",
        )["draft"]
        self.assertEqual(self.center_snapshot(), before, "Preparing/editing must not contact official storage")
        sent = self.send(draft)
        share_id = sent["draft"]["share_id"]
        self.assertEqual(sent["draft"]["status"], "sent")
        link = self.clients["recipient"].item(share_id)["item"]["share_url"]
        self.assertEqual(link, self.connection["origin"] + "/share/" + share_id)
        official_preview = self.clients["recipient"].request(
            "GET", "/api/sharing/preview",
            query={"share_id": share_id, "path": "notes/for-friend.md"},
        )
        self.assertEqual(official_preview["account_id"], self.connection["recipient"]["account_id"])
        self.assertEqual(official_preview["item"]["share_url"], link)
        self.assertEqual(official_preview["preview"]["file"]["text"], "Edited attachment copy.")
        self.assertEqual(
            official_preview["preview"]["source"]["ref"], "project://demo",
        )
        inbox = self.services["recipient"].mailbox("inbox")
        self.assertIn(share_id, [item["id"] for item in inbox["items"]])
        self.assertEqual(self.spaces["recipient"].projects.list_projects()["projects"], [])
        preview = self.services["recipient"].import_preview(share_id)["preview"]
        self.assertTrue(preview["can_commit"], preview)
        result = self.services["recipient"].import_commit(preview["id"], preview["digest"])["result"]
        self.assertEqual(result["status"], "imported")
        received = self.spaces["recipient"].projects.read_resource(
            result["project_ref"], ref="notes/for-friend.md",
        )
        self.assertEqual(received["content"], "Edited attachment copy.")
        self.assertEqual(self.spaces["sender"].projects.read_resource(
            "project://demo", ref="notes/for-friend.md",
        )["content"], "A private original.")
        for path in (self.root / "center").rglob("*"):
            if path.is_file():
                self.assertNotIn(b"Unsent private review text.", path.read_bytes())
                self.assertNotIn(b"Edited attachment copy.", path.read_bytes())

    def test_uncertain_send_queries_the_real_center_and_does_not_duplicate(self):
        original = self.clients["sender"]

        class LostResponse:
            def __getattr__(self, name):
                return getattr(original, name)

            def send(self, payload):
                original.send(payload)
                raise SharingTransportError("simulated_lost_response_after_real_accept", uncertain=True)

        self.services["sender"].client_factory = lambda: LostResponse()
        draft = self.draft()
        with self.assertRaises(SharingTransportError):
            self.send(draft)
        unknown = self.services["sender"].get_draft(draft["id"])["draft"]
        self.assertEqual(unknown["status"], "unknown")
        self.services["sender"].client_factory = lambda: original
        result = self.send(unknown)
        self.assertTrue(result["replayed"])
        items = self.services["recipient"].mailbox("inbox")["items"]
        self.assertEqual(len([item for item in items if item["draft_id"] == draft["id"]]), 1)

    def test_recipient_cannot_revoke_and_sender_revocation_prevents_download(self):
        sent = self.send(self.draft())
        share_id = sent["draft"]["share_id"]
        with self.assertRaises(SharingTransportError):
            self.services["recipient"].revoke(share_id)
        self.services["sender"].revoke(share_id)
        item = self.services["recipient"].get_item(share_id)["item"]
        self.assertIsNotNone(item["revoked_at"])
        with self.assertRaises(SharingTransportError):
            self.clients["recipient"].package(share_id)


@unittest.skipUnless(ENABLED, "Set OC_SHARING_CENTER_INTEGRATION=1 after building official/identity.")
class SharingOwnInstancesIntegrationTests(SharingCenterFixture, unittest.TestCase):
    IDENTITY_OVERRIDES = {
        party: {
            "issuer": "https://identity.sharing-fixture.test", "subject": "one-owner-two-instances",
            "email": "same-owner@sharing-fixture.test", "display_name": "Same owner",
        } for party in ("sender", "recipient")
    }

    def test_one_account_has_global_mail_but_private_drafts_and_import_receipts(self):
        self.assertEqual(self.connection["sender"]["account_id"], self.connection["recipient"]["account_id"])
        self.assertNotEqual(self.connection["sender"]["instance_id"], self.connection["recipient"]["instance_id"])
        draft = self.draft()
        self.assertEqual(self.services["recipient"].list_drafts(), {"drafts": []})
        sent = self.send(draft)
        share_id = sent["draft"]["share_id"]
        preview = self.services["recipient"].import_preview(share_id)["preview"]
        result = self.services["recipient"].import_commit(preview["id"], preview["digest"])["result"]
        self.assertEqual(result["status"], "imported")
        self.assertEqual(
            self.services["recipient"].get_item(share_id)["item"]["local"]["state"], "imported",
        )
        self.assertEqual(
            self.services["sender"].get_item(share_id)["item"]["local"]["state"], "not_downloaded",
        )
        self.assertNotIn("local", self.clients["sender"].item(share_id)["item"])
        repeated = self.services["recipient"].import_preview(share_id)["preview"]
        self.assertFalse(repeated["can_commit"])
        self.assertEqual(repeated["id"], preview["id"])
        self.assertEqual(len(self.spaces["recipient"].projects.list_projects()["projects"]), 1)


if __name__ == "__main__":
    unittest.main()
