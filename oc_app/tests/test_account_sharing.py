from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
import gc
from pathlib import Path
import tempfile
import unittest

from oc_app.bootstrap.storage import storage_runtime
from oc_app.modules.account.adapters.sharing_store import SharingRepository
from oc_app.modules.account.application.sharing import AccountSharing
from oc_app.modules.account.api.sharing import (
    SharingCommittedError, SharingConflictError, SharingTransportError, SharingUnavailable,
)
from oc_app.modules.account.domain.sharing import MAX_BODY_BYTES, SharingActor, draft_fields
from oc_app.platform.resource_package import build_resource_package, read_resource_package


class ProjectPackages:
    def __init__(self):
        self.content = b"original\n"
        self.snapshots = 0
        self.allowed = True
        self.commits = 0

    def authorize(self, ref):
        if not self.allowed:
            raise PermissionError("project_read_revoked")

    def snapshot(self, slug, *, paths=None):
        self.authorize(slug)
        self.snapshots += 1
        return build_resource_package(
            kind="project", source={"ref": f"project://{slug}", "title": "Demo", "revision": "1"},
            metadata={"project": {"title": "Demo", "description": "", "types": [], "tags": []}},
            files={"notes/a.md": self.content}, created_at="2026-11-26T12:00:00Z",
        )

    def preview(self, package, *, target_slug=None):
        return {
            "kind": "project", "source_ref": package.manifest["source"]["ref"],
            "target_slug": target_slug or "demo-shared",
            "files": [{**row, "action": "create"} for row in package.manifest["files"]],
            "dependencies": [], "conflicts": [], "can_commit": True,
            "declaration": package.manifest["metadata"]["project"],
        }

    def commit(self, package, plan):
        self.commits += 1
        return {"kind": "project", "status": "imported",
                "project_ref": f"project://{plan['target_slug']}"}


class Center:
    instance_id = "instance_test"
    account = {"owner_id": "account_owner", "issuer": "https://identity.test", "subject": "person_owner"}

    def __init__(self):
        self.calls = []
        self.sent = {}
        self.fail_after_accept = False

    def status(self):
        self.calls.append("status")
        return {"enabled": True, "account": {"id": "account_owner", "email": "owner@example.test",
                                           "display_name": "Owner"}, "instance_id": self.instance_id}

    def send_status(self, intent_id):
        self.calls.append("send-status")
        return ({"state": "accepted", "item": self.sent[intent_id]}
                if intent_id in self.sent else {"state": "not_found"})

    def send(self, payload):
        self.calls.append("send")
        item = {
            "id": "share_" + payload["intent_id"], "sender_account_id": "account_owner",
            "source_instance_id": self.instance_id, **payload,
        }
        self.sent[payload["intent_id"]] = item
        if self.fail_after_accept:
            self.fail_after_accept = False
            raise SharingTransportError("response_lost_after_accept", uncertain=True)
        return {"item": item, "replayed": False}

    def item(self, share_id):
        return {"item": next(row for row in self.sent.values() if row["id"] == share_id)}

    def package(self, share_id):
        return base64.b64decode(self.item(share_id)["item"]["package_base64"])

    def mailbox(self, folder, cursor=None):
        self.calls.append("mailbox")
        return {"schema": "oc.share-mailbox/1", "folder": folder,
                "items": list(self.sent.values()), "next_cursor": None}

    def revoke(self, share_id):
        self.calls.append("revoke")
        return {"revoked": True, "share_id": share_id}


class Catalog:
    def list(self, **query):
        return {"entries": [], "source": "test fixture"}


class AccountSharingFixture:
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(
            prefix="oc-sharing-test-", dir=str(Path(tempfile.gettempdir()).resolve()),
        )
        self.runtime = storage_runtime(Path(self.temp.name).resolve() / "object.db")
        self.runtime.initialize()
        self.repository = SharingRepository(factory=self.runtime.relational)
        self.projects = ProjectPackages()
        self.center = Center()
        self.now = datetime(2026, 11, 26, 12, 0, tzinfo=timezone.utc)
        self.actor = SharingActor(
            "principal://owner", interactive=True,
            identity_links=(("https://identity.test", "person_owner"),),
        )
        self.service = AccountSharing(
            repository=self.repository, actor=lambda: self.actor,
            projects=self.projects, team=self.projects, catalog=Catalog(),
            client=lambda: self.center,
            clock=lambda: self.now.isoformat().replace("+00:00", "Z"),
        )

    def tearDown(self):
        self.runtime.relational.close_pooled()
        gc.collect()
        self.temp.cleanup()

    def draft(self, **kwargs):
        return self.service.create_draft(
            "project://demo", recipients=["account_friend"], **kwargs,
        )["draft"]

    def send(self, draft):
        return self.service.send_draft(
            draft["id"], draft["revision"], draft["attachments"][0]["digest"],
        )


class AccountSharingTests(AccountSharingFixture, unittest.TestCase):
    def test_preparing_and_editing_never_contact_the_center(self):
        draft = self.draft()
        self.service.update_draft(draft["id"], 1, body="review me")
        self.assertEqual(self.center.calls, [])
        self.assertEqual(self.service.get_draft(draft["id"])["draft"]["body"], "review me")

    def test_drafts_survive_repository_recreation_without_exposing_package_or_intent(self):
        draft = self.draft()
        reopened = SharingRepository(factory=self.runtime.relational)
        self.assertTrue(reopened.get(self.actor.owner_ref, draft["id"])["package"])
        public = self.service.list_drafts()["drafts"][0]
        self.assertNotIn("package", public)
        self.assertNotIn("intent", public)
        self.assertNotIn("selection", public)

    def test_owner_isolation_uses_principal_not_admin_status_or_email(self):
        draft = self.draft()
        self.actor = SharingActor("principal://other", interactive=True)
        self.assertEqual(self.service.list_drafts(), {"drafts": []})
        with self.assertRaises(FileNotFoundError):
            self.service.get_draft(draft["id"])
        self.assertIsNone(self.service.status()["account"])
        with self.assertRaises(PermissionError):
            self.service.mailbox("inbox")
        self.assertEqual(self.center.calls, [])

    def test_project_scoped_agents_do_not_gain_unrelated_personal_draft_access(self):
        draft = self.draft()
        self.projects.allowed = False
        self.assertEqual(self.service.get_draft(draft["id"])["draft"]["id"], draft["id"])
        self.actor = SharingActor(
            self.actor.owner_ref, interactive=False, identity_links=self.actor.identity_links,
        )
        self.assertEqual(self.service.list_drafts(), {"drafts": []})
        for operation in (
            lambda: self.service.get_draft(draft["id"]),
            lambda: self.service.read_draft_file(draft["id"], "notes/a.md"),
            lambda: self.service.update_draft(draft["id"], 1, body="not allowed"),
            lambda: self.service.edit_draft_file(draft["id"], 1, "notes/a.md", "not allowed"),
            lambda: self.service.delete_draft(draft["id"], 1),
        ):
            with self.assertRaises(FileNotFoundError):
                operation()
        self.assertEqual(self.center.calls, [])

    def test_agent_credentials_do_not_implicitly_gain_the_global_platform_mailbox(self):
        self.actor = SharingActor(
            self.actor.owner_ref, interactive=False, identity_links=self.actor.identity_links,
        )
        for operation in (
            lambda: self.service.mailbox("inbox"),
            lambda: self.service.get_item("share_opaque"),
            lambda: self.service.import_preview("share_opaque"),
        ):
            with self.assertRaises(PermissionError):
                operation()
        self.assertEqual(self.center.calls, [])

    def test_authorized_agent_can_still_edit_the_selected_private_draft(self):
        draft = self.draft()
        self.actor = SharingActor(
            self.actor.owner_ref, interactive=False, identity_links=self.actor.identity_links,
        )
        updated = self.service.update_draft(draft["id"], 1, body="Agent prepared this for review")["draft"]
        edited = self.service.edit_draft_file(
            draft["id"], updated["revision"], "notes/a.md", "Agent edited a private copy",
        )["draft"]
        self.assertEqual(edited["status"], "draft")
        self.assertEqual(self.service.get_draft(draft["id"])["draft"]["revision"], 3)
        self.assertEqual(self.center.calls, [])

    def test_stale_cas_cannot_overwrite_human_edit(self):
        draft = self.draft()
        self.service.update_draft(draft["id"], 1, body="new")
        with self.assertRaises(SharingConflictError):
            self.service.update_draft(draft["id"], 1, body="old")
        self.assertEqual(self.service.get_draft(draft["id"])["draft"]["body"], "new")

    def test_attachment_edit_is_a_private_copy_and_changes_the_review_digest(self):
        draft = self.draft()
        updated = self.service.edit_draft_file(draft["id"], 1, "notes/a.md", "draft copy\n")["draft"]
        self.assertNotEqual(updated["attachments"][0]["digest"], draft["attachments"][0]["digest"])
        self.assertEqual(self.projects.content, b"original\n")
        self.assertEqual(self.service.read_draft_file(draft["id"], "notes/a.md")["content"], "draft copy\n")
        with self.assertRaises(SharingConflictError):
            self.service.send_draft(updated["id"], updated["revision"], draft["attachments"][0]["digest"])
        self.assertNotIn("send", self.center.calls)

    def test_source_updates_do_not_silently_replace_a_reviewed_snapshot(self):
        draft = self.draft()
        self.projects.content = b"new source\n"
        result = self.send(draft)
        sent = next(iter(self.center.sent.values()))
        package = read_resource_package(base64.b64decode(sent["package_base64"]))
        self.assertEqual(package.files["notes/a.md"], b"original\n")
        self.assertEqual(self.projects.snapshots, 1)
        self.assertEqual(result["draft"]["status"], "sent")

    def test_explicit_refresh_uses_original_selection_and_requires_new_revision(self):
        draft = self.draft(paths=["notes/a.md"])
        self.projects.content = b"new source\n"
        updated = self.service.update_draft(draft["id"], 1, refresh_attachment=True)["draft"]
        self.assertEqual(updated["revision"], 2)
        self.assertNotEqual(updated["attachments"][0]["digest"], draft["attachments"][0]["digest"])
        with self.assertRaises(SharingConflictError):
            self.send(draft)

    def test_agent_cannot_send_even_with_owner_identity(self):
        draft = self.draft()
        self.actor = SharingActor(
            self.actor.owner_ref, interactive=False, identity_links=self.actor.identity_links,
        )
        with self.assertRaises(PermissionError):
            self.send(draft)
        self.assertEqual(self.center.calls, [])

    def test_explicitly_disabled_center_does_not_break_private_drafts(self):
        self.center.status = lambda: {"enabled": False}
        draft = self.draft()
        status = self.service.status()
        self.assertFalse(status["enabled"])
        self.assertFalse(status["can_send"])
        with self.assertRaises(SharingUnavailable):
            self.send(draft)
        self.assertEqual(self.service.get_draft(draft["id"])["draft"]["status"], "draft")

    def test_live_source_permission_is_rechecked_before_send(self):
        draft = self.draft()
        self.projects.allowed = False
        with self.assertRaises(PermissionError):
            self.send(draft)
        self.assertNotIn("send", self.center.calls)

    def test_response_loss_is_reconciled_without_another_delivery(self):
        draft = self.draft()
        self.center.fail_after_accept = True
        with self.assertRaises(SharingTransportError):
            self.send(draft)
        unknown = self.service.get_draft(draft["id"])["draft"]
        self.assertEqual(unknown["status"], "unknown")
        with self.assertRaises(SharingConflictError):
            self.service.update_draft(unknown["id"], unknown["revision"], body="cannot change uncertain mail")
        result = self.send(unknown)
        self.assertEqual(result["draft"]["status"], "sent")
        self.assertTrue(result["replayed"])
        self.assertEqual(self.center.calls.count("send"), 1)
        self.assertEqual(next(iter(self.center.sent.values()))["draft_revision"], 1)

    def test_double_click_after_accept_returns_the_original_intent(self):
        draft = self.draft()
        first = self.send(draft)
        second = self.send(draft)
        self.assertEqual(first["draft"]["share_id"], second["draft"]["share_id"])
        self.assertEqual(self.center.calls.count("send"), 1)

    def test_accepted_send_with_failed_local_receipt_is_not_reported_as_unsent(self):
        draft = self.draft()
        update = self.repository.update

        def fail_receipt(*args, **changes):
            if changes.get("status") == "sent":
                raise SharingUnavailable("injected_local_receipt_failure")
            return update(*args, **changes)

        self.repository.update = fail_receipt
        with self.assertLogs("oc_app.modules.account.application.sharing", level="ERROR"), \
                self.assertRaises(SharingCommittedError) as failure:
            self.send(draft)
        self.assertTrue(failure.exception.committed)
        self.assertFalse(failure.exception.retry_safe)
        self.assertTrue(failure.exception.result["share_id"])
        self.repository.update = update
        self.now += timedelta(minutes=11)
        stale = self.service.get_draft(draft["id"])["draft"]
        self.assertEqual(stale["status"], "unknown")
        self.assertEqual(self.send(stale)["draft"]["status"], "sent")
        self.assertEqual(self.center.calls.count("send"), 1)

    def test_import_preview_is_actor_digest_and_expiry_bound_and_commit_replays(self):
        draft = self.draft()
        sent = self.send(draft)
        preview = self.service.import_preview(sent["draft"]["share_id"])["preview"]
        with self.assertRaises(SharingConflictError):
            self.service.import_commit(preview["id"], "bad")
        result = self.service.import_commit(preview["id"], preview["digest"])
        replay = self.service.import_commit(preview["id"], preview["digest"])
        self.assertEqual(result["result"], replay["result"])
        self.assertEqual(self.projects.commits, 1)

    def test_mailbox_local_receipts_survive_refresh_without_reimporting_the_same_share(self):
        sent = self.send(self.draft())
        share_id = sent["draft"]["share_id"]
        self.assertEqual(self.service.get_item(share_id)["item"]["local"]["state"], "not_downloaded")
        preview = self.service.import_preview(share_id)["preview"]
        self.assertEqual(self.service.get_item(share_id)["item"]["local"]["state"], "downloaded")
        self.assertEqual(self.service.read_import_preview(preview["id"])["preview"]["id"], preview["id"])
        self.service.import_commit(preview["id"], preview["digest"])
        local = self.service.get_item(share_id)["item"]["local"]
        self.assertEqual(local["state"], "imported")
        self.assertEqual(local["result"]["project_ref"], "project://demo-shared")

        def must_not_redownload(share_id):
            raise AssertionError("an applied default import must reuse its local receipt")

        self.center.package = must_not_redownload
        repeated = self.service.import_preview(share_id)["preview"]
        self.assertFalse(repeated["can_commit"])
        self.assertEqual(repeated["id"], preview["id"])
        self.assertEqual(repeated["result"]["status"], "imported")
        self.assertEqual(self.projects.commits, 1)

    def test_expired_preview_never_applies(self):
        draft = self.draft()
        sent = self.send(draft)
        preview = self.service.import_preview(sent["draft"]["share_id"])["preview"]
        self.now += timedelta(minutes=31)
        with self.assertRaises(SharingConflictError):
            self.service.import_commit(preview["id"], preview["digest"])
        self.assertEqual(self.projects.commits, 0)

    def test_exact_preview_expiry_does_not_depend_on_rfc3339_fraction_format(self):
        sent = self.send(self.draft())
        preview = self.service.import_preview(sent["draft"]["share_id"])["preview"]
        self.now += timedelta(minutes=30, microseconds=500)
        with self.assertRaises(SharingConflictError):
            self.service.import_commit(preview["id"], preview["digest"])
        self.assertEqual(self.projects.commits, 0)

    def test_applied_import_with_failed_receipt_does_not_apply_again(self):
        sent = self.send(self.draft())
        preview = self.service.import_preview(sent["draft"]["share_id"])["preview"]

        def fail_receipt(*args, **kwargs):
            raise SharingUnavailable("injected_import_receipt_failure")

        self.repository.finish_preview = fail_receipt
        with self.assertLogs("oc_app.modules.account.application.sharing", level="ERROR"), \
                self.assertRaises(SharingCommittedError) as failure:
            self.service.import_commit(preview["id"], preview["digest"])
        self.assertTrue(failure.exception.committed)
        with self.assertRaises(SharingConflictError):
            self.service.import_commit(preview["id"], preview["digest"])
        self.assertEqual(self.projects.commits, 1)

    def test_exact_input_budgets_are_enforced(self):
        valid = draft_fields(subject="x" * 160, body="a" * MAX_BODY_BYTES,
                             recipients=[f"account_{i}" for i in range(10)])
        self.assertEqual(len(valid["recipients"]), 10)
        for arguments in (
            {"subject": "x" * 161, "body": "", "recipients": []},
            {"subject": "x", "body": "a" * (MAX_BODY_BYTES + 1), "recipients": []},
            {"subject": "x", "body": "", "recipients": [f"a{i}" for i in range(11)]},
            {"subject": "x", "body": "", "recipients": ["same", "same"]},
        ):
            with self.subTest(arguments=str(arguments)[:80]), self.assertRaises(ValueError):
                draft_fields(**arguments)


if __name__ == "__main__":
    unittest.main()
