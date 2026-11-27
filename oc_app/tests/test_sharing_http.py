from __future__ import annotations

import asyncio
import json
import unittest

from contexture import Principal, current_principal

from oc_app.http_api.sharing import SharingHttpApplication
from oc_app.modules.account.domain.sharing import SharingActor
from oc_app.platform.resource_package import read_resource_package
from oc_app.tests.test_account_sharing import AccountSharingFixture


class SharingHttpTests(AccountSharingFixture, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.kind = "app_session"
        self.authenticated = True

        async def authenticate(request):
            return Principal(subject="owner", claims={"credential_kind": self.kind}) if self.authenticated else None

        self.http = SharingHttpApplication(authenticate, self.service)

        def actor():
            principal = current_principal()
            return (SharingActor(
                "principal://owner", interactive=principal.claims["credential_kind"] in {"app_session", "account_session"},
                identity_links=(("https://identity.test", "person_owner"),),
            ) if principal is not None else self.actor)
        self.service.actor = actor

    def request(self, method, suffix, body=None, query=""):
        async def call():
            output = []

            async def receive():
                return {"type": "http.request", "body": json.dumps(body or {}).encode(), "more_body": False}

            async def send(value):
                output.append(value)

            await self.http.try_handle(
                {"type": "http", "method": method, "path": "/v1/account/sharing" + suffix,
                 "query_string": query.encode(), "headers": []},
                receive, send,
            )
            status = output[0]["status"]
            self.last_headers = dict(output[0]["headers"])
            raw = output[-1]["body"]
            return status, raw if self.last_headers.get(b"content-type") == b"application/zip" else json.loads(raw)
        return asyncio.run(call())

    def test_http_create_and_edit_round_trip(self):
        status, value = self.request("POST", "/drafts/create", {"source_ref": "project://demo"})
        self.assertEqual(status, 200)
        draft = value["draft"]
        status, value = self.request("POST", "/drafts/update", {
            "draft_id": draft["id"], "expected_revision": draft["revision"], "body": "from UI",
        })
        self.assertEqual(status, 200)
        self.assertEqual(value["draft"]["body"], "from UI")
        self.assertEqual(self.center.calls, [])

    def test_http_agent_final_send_is_refused_server_side(self):
        draft = self.draft()
        self.kind = "oauth_mcp"
        status, value = self.request("POST", "/drafts/send", {
            "draft_id": draft["id"], "expected_revision": draft["revision"],
            "confirmed_digest": draft["attachments"][0]["digest"],
        })
        self.assertEqual(status, 403)
        self.assertEqual(value["error"], "forbidden")
        self.assertEqual(self.center.calls, [])

    def test_http_agent_cannot_bypass_the_platform_mailbox_boundary(self):
        for kind in ("oauth_mcp", "hand"):
            self.kind = kind
            self.assertEqual(self.request("GET", "/mailbox", query="folder=inbox")[0], 403)
        self.assertEqual(self.center.calls, [])

    def test_accepted_team_with_pending_publication_returns_committed_metadata(self):
        self.service.import_commit = lambda **arguments: {
            "result": {"kind": "team", "status": "imported", "revision": 2},
        }

        async def fail_publication():
            raise RuntimeError("injected_publication_failure")

        self.http.after_team_commit = fail_publication
        with self.assertLogs("oc_app.http_api.sharing", level="ERROR"):
            status, value = self.request("POST", "/import/commit", {
                "preview_id": "preview_known", "expected_digest": "reviewed",
            })
        self.assertEqual(status, 503)
        self.assertTrue(value["committed"])
        self.assertTrue(value["retry_safe"])
        self.assertEqual(value["result"]["revision"], 2)

    def test_http_cannot_forge_human_confirmation_or_inject_owner(self):
        status, _ = self.request("POST", "/drafts/create", {
            "source_ref": "project://demo", "owner_ref": "principal://somebody",
        })
        self.assertEqual(status, 422)
        status, _ = self.request("GET", "/draft", query="id=a&id=b")
        self.assertEqual(status, 422)
        self.authenticated = False
        self.assertEqual(self.request("GET", "/drafts")[0], 401)

    def test_http_revisions_and_file_edit_match_the_contract(self):
        draft = self.draft()
        status, value = self.request("GET", "/draft-file", query=f"id={draft['id']}&path=notes%2Fa.md")
        self.assertEqual(status, 200)
        self.assertTrue(value["editable"])
        status, value = self.request("POST", "/drafts/file", {
            "draft_id": draft["id"], "expected_revision": 1,
            "path": "notes/a.md", "body": "edited in draft",
        })
        self.assertEqual(status, 200)
        self.assertEqual(value["draft"]["revision"], 2)
        status, _ = self.request("POST", "/drafts/update", {
            "draft_id": draft["id"], "expected_revision": 1, "body": "stale",
        })
        self.assertEqual(status, 409)

    def test_review_download_is_the_private_frozen_package_not_a_cloud_upload(self):
        draft = self.draft()
        status, raw = self.request("GET", "/draft-package", query=f"id={draft['id']}")
        self.assertEqual(status, 200)
        package = read_resource_package(raw)
        self.assertEqual(package.digest, draft["attachments"][0]["digest"])
        self.assertEqual(self.last_headers[b"cache-control"], b"no-store")
        self.assertTrue(self.last_headers[b"content-disposition"].startswith(b"attachment;"))
        self.assertEqual(self.center.calls, [])


if __name__ == "__main__":
    unittest.main()
