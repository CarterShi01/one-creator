"""A cloud-center owner may request only the product-owned signed updater."""

from __future__ import annotations

import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from contexture import Principal

from oc_app.http_api.application import build_module_route_api
from oc_app.modules.system.instance.application import InstanceUpdate, UpdateRejected
from oc_app.platform.invocation.permissions import PermissionRequired


class _Auth:
    async def __call__(self, request):
        return Principal(subject="alice", claims={})


def _call(app, method):
    messages = iter([{"type": "http.request", "body": b"{}", "more_body": False}])
    sent = []
    asyncio.run(app.try_handle(
        {"type": "http", "method": method, "path": "/v1/system/update",
         "query_string": b"", "headers": [(b"authorization", b"Bearer human")]},
        lambda: asyncio.sleep(0, result=next(messages)),
        lambda message: asyncio.sleep(0, result=sent.append(message)),
    ))
    return sent[0]["status"], json.loads(sent[1]["body"])


class InstanceUpdateTest(unittest.TestCase):
    def facade(self, root: Path | None, *, permissions=(), founder=False):
        return InstanceUpdate(
            root,
            actor=lambda: SimpleNamespace(founder=founder, permissions=frozenset(permissions)),
            current_release="1.2.3-abcdefabcdef",
        )

    def test_unmanaged_runtime_has_no_server_update_authority(self) -> None:
        facade = self.facade(None, founder=True)
        view = facade.status()
        self.assertEqual((view["managed"], view["automatic"], view["can_update"], view["phase"]),
                         (False, False, False, "idle"))
        with self.assertRaises(UpdateRejected):
            facade.request()

    def test_only_an_account_manager_can_create_the_argument_free_request(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "update"
            (root / "requests").mkdir(parents=True)
            reader = self.facade(root)
            self.assertFalse(reader.status()["can_update"])
            with self.assertRaises(PermissionRequired):
                reader.request()
            self.assertFalse((root / "requests" / "check").exists())

            manager = self.facade(root, permissions={"account.manage"})
            requested = manager.request()
            self.assertEqual((requested["requested"], requested["phase"]), (True, "requested"))
            self.assertEqual((root / "requests" / "check").read_text(),
                             "check-official-release\n")
            self.assertEqual((root / "requests" / "check").stat().st_mode & 0o777, 0o600)

    def test_signed_updater_receipt_is_projected_without_trusting_extra_fields(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "status.json").write_text(json.dumps({
                "schema": "contextoctopus.server-update/1",
                "phase": "downloading", "percent": 45,
                "candidate_release": "1.3.0-bbbbbbbbbbbb",
                "updated_at": "2026-11-20T12:00:00Z",
                "secret": "must-not-leak",
            }))
            view = self.facade(root, founder=True).status()
            self.assertEqual((view["phase"], view["percent"], view["current_version"]),
                             ("downloading", 45, "1.2.3"))
            self.assertNotIn("secret", view)

    def test_request_refuses_a_link_in_place_of_the_installer_owned_inbox(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "update"
            root.mkdir()
            outside = Path(directory) / "outside"
            outside.mkdir()
            (root / "requests").symlink_to(outside, target_is_directory=True)
            with self.assertRaises(UpdateRejected) as raised:
                self.facade(root, founder=True).request()
            self.assertEqual(raised.exception.code, "request_unavailable")

    def test_request_never_follows_a_link_at_the_installer_marker(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "update"
            (root / "requests").mkdir(parents=True)
            outside = Path(directory) / "outside"
            outside.write_text("keep\n")
            (root / "requests" / "check").symlink_to(outside)
            with self.assertRaises(UpdateRejected) as raised:
                self.facade(root, founder=True).request()
            self.assertEqual(raised.exception.code, "request_failed")
            self.assertEqual(outside.read_text(), "keep\n")

    def test_http_contract(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "update"
            (root / "requests").mkdir(parents=True)
            reader = build_module_route_api(
                SimpleNamespace(instance_update_api=self.facade(root)), _Auth())
            status, body = _call(reader, "GET")
            self.assertEqual((status, body["schema"], body["can_update"]),
                             (200, "oc.instance-update/1", False))
            self.assertEqual(_call(reader, "POST"), (
                403, {"error": "permission_required", "permission": "account.manage"}))

            manager = build_module_route_api(SimpleNamespace(
                instance_update_api=self.facade(root, founder=True)), _Auth())
            status, body = _call(manager, "POST")
            self.assertEqual((status, body["requested"], body["phase"]),
                             (200, True, "requested"))


if __name__ == "__main__":
    unittest.main()
