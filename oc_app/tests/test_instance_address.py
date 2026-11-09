"""The access address is read by everyone and changed only by an account manager."""

from __future__ import annotations

import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from contexture import Principal

from oc_app.http_api.application import build_module_route_api
from oc_app.modules.operations.application import AddressRejected, InstanceAddress


class _Auth:
    async def __call__(self, request):
        return Principal(subject="alice", claims={})


def _call(app, method, body=None):
    messages = iter([{"type": "http.request", "body": json.dumps(body or {}).encode(),
                      "more_body": False}])
    sent = []
    asyncio.run(app.try_handle(
        {"type": "http", "method": method, "path": "/v1/system/address",
         "query_string": b"", "headers": [(b"authorization", b"Bearer human")]},
        lambda: asyncio.sleep(0, result=next(messages)),
        lambda message: asyncio.sleep(0, result=sent.append(message)),
    ))
    return sent[0]["status"], json.loads(sent[1]["body"])


CLOUD = {"placement": "private-cloud", "public_host": "93.184.216.34", "address_kind": "ip",
         "origin": "https://93.184.216.34", "workbench_origin": "https://93.184.216.34:8443",
         "pending_host": None, "certificate": None, "last_change": None}


class InstanceAddressTest(unittest.TestCase):
    def facade(self, *, permissions=(), founder=False, info=CLOUD, root=Path("/instance")):
        self.changes: list[tuple] = []

        def change(instance_root, host, acknowledged):
            self.changes.append((instance_root, host, acknowledged))
            if host == "wrong.example.com" and not acknowledged:
                raise AddressRejected("address_mismatch", "域名指向别处。")
            return {**info, "pending_host": host, "changed": True}

        return InstanceAddress(
            root, actor=lambda: SimpleNamespace(founder=founder, permissions=frozenset(permissions)),
            read=lambda _: info, change=change)

    def test_unmanaged_runtime_reports_nothing_to_change(self) -> None:
        facade = self.facade(root=None, founder=True)
        self.assertEqual(facade.status()["managed"], False)
        self.assertEqual(facade.status()["can_change"], False)
        with self.assertRaises(AddressRejected):
            facade.change("oc.example.com")

    def test_a_caller_that_cannot_be_resolved_reads_nothing(self) -> None:
        class NotAMember(RuntimeError):
            pass

        def refuse():
            raise NotAMember("no membership")

        for root in (None, Path("/instance")):
            facade = InstanceAddress(root, actor=refuse, read=lambda _: CLOUD)
            with self.assertRaises(NotAMember):
                facade.status()
            with self.assertRaises(NotAMember):
                facade.change("oc.example.com")

    def test_only_an_account_manager_of_a_private_cloud_may_change(self) -> None:
        self.assertFalse(self.facade().status()["can_change"])
        self.assertTrue(self.facade(permissions={"account.manage"}).status()["can_change"])
        self.assertTrue(self.facade(founder=True).status()["can_change"])
        local = {**CLOUD, "placement": "local", "public_host": None, "address_kind": None}
        self.assertFalse(self.facade(founder=True, info=local).status()["can_change"])

    def test_http_contract(self) -> None:
        reader = build_module_route_api(
            SimpleNamespace(instance_address_api=self.facade()), _Auth())
        status, body = _call(reader, "GET")
        self.assertEqual((status, body["schema"], body["origin"], body["can_change"]),
                         (200, "oc.instance-address/1", "https://93.184.216.34", False))
        self.assertEqual(_call(reader, "POST", {"public_host": "oc.example.com"}), (
            403, {"error": "permission_required", "permission": "account.manage"}))
        self.assertEqual(self.changes, [])

        manager = build_module_route_api(SimpleNamespace(
            instance_address_api=self.facade(permissions={"account.manage"})), _Auth())
        status, body = _call(manager, "POST", {"public_host": "oc.example.com"})
        self.assertEqual((status, body["changed"], body["pending_host"]),
                         (200, True, "oc.example.com"))
        status, body = _call(manager, "POST", {"public_host": "wrong.example.com"})
        self.assertEqual((status, body["error"]), (422, "address_mismatch: 域名指向别处。"))
        status, body = _call(manager, "POST", {"public_host": "wrong.example.com",
                                                 "acknowledge_mismatch": True})
        self.assertEqual((status, self.changes[-1][1:]), (200, ("wrong.example.com", True)))
        self.assertEqual(_call(manager, "POST", {"public_host": 7})[0], 422)
        self.assertEqual(_call(manager, "POST", {"host": "x"})[0], 422)

    def test_reads_and_asks_the_native_runtime(self) -> None:
        import base64
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from deployment.native import state
        pem = Ed25519PrivateKey.generate().public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "instance"
            state.initialize(root, release_id="1.2.3-abcdefabcdef",
                             official_home="https://home.example.com",
                             handoff_public_key_b64=base64.b64encode(pem).decode(),
                             public_host="93.184.216.34")
            facade = InstanceAddress(root, actor=lambda: SimpleNamespace(
                founder=True, permissions=frozenset()))
            view = facade.status()
            self.assertEqual((view["managed"], view["placement"], view["origin"], view["can_change"]),
                             (True, "private-cloud", "https://93.184.216.34", True))
            with self.assertRaises(AddressRejected) as raised:
                facade.change("10.0.0.1")
            self.assertEqual(raised.exception.code, "address_invalid")
            moved = facade.change("8.8.8.8")  # the unit is stopped: applied at once
            self.assertEqual((moved["changed"], moved["origin"]), (True, "https://8.8.8.8"))


if __name__ == "__main__":
    unittest.main()
