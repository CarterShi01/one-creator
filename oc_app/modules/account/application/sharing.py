"""Private drafts and explicit sharing; Agent work messages are not involved."""

from __future__ import annotations

import base64
from collections.abc import Callable
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
import hashlib
import json
import logging
from uuid import uuid4

from oc_app.platform.change_emission import emit_change
from oc_app.platform.resource_package import (
    MAX_PACKAGE_BYTES, ResourcePackage, build_resource_package, read_resource_package,
)

from ..api.sharing import (
    SharingCommittedError, SharingConflictError, SharingTransportError, SharingUnavailable,
)
from ..domain.sharing import (
    MAX_BODY_BYTES, MAX_RECIPIENTS, SharingActor, draft_fields, revision, source_ref, utc_now,
)
from .sharing_ports import (
    DraftStore, ExpertDirectory, OfficialSharing, OwnerBatch, ProjectPackages, TeamPackages,
)


_LOG = logging.getLogger(__name__)
_LIMITS = {"package_bytes": MAX_PACKAGE_BYTES, "body_bytes": MAX_BODY_BYTES,
           "recipients": MAX_RECIPIENTS}
_SEND_STALE_SECONDS = 600


class _PartialOwnerImport(RuntimeError):
    def __init__(self, result: dict):
        super().__init__(str(result.get("message") or "owner_import_partially_applied"))
        self.result = result


def _time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


class AccountSharing:
    def __init__(
        self, *, repository: DraftStore, actor: Callable[[], SharingActor],
        projects: ProjectPackages, team: TeamPackages, catalog: ExpertDirectory,
        client: Callable[[], OfficialSharing | None],
        clock: Callable[[], str] = utc_now, changes=None, group_changes: OwnerBatch | None = None,
    ):
        self.repository = repository
        self.actor = actor
        self.projects = projects
        self.team = team
        self.experts = catalog
        self.client_factory = client
        self.clock = clock
        self.changes = changes
        self.group_changes = group_changes

    def _actor(self) -> SharingActor:
        actor = self.actor()
        if not actor.owner_ref:
            raise PermissionError("share_authenticated_account_required")
        return actor

    def _client(self, actor: SharingActor, *, online: bool = True) -> OfficialSharing:
        client = self.client_factory()
        if client is None:
            raise SharingUnavailable("official_sharing_instance_not_bound")
        identity = (client.account["issuer"], client.account["subject"])
        if identity not in actor.identity_links:
            raise PermissionError("sharing_requires_the_verified_bound_account_not_an_admin_or_email_alias")
        if online:
            status = client.status()
            if status.get("enabled") is not True:
                raise SharingUnavailable("official_sharing_disabled")
        return client

    def status(self) -> dict:
        actor = self._actor()
        base = {"limits": _LIMITS, "account": None, "instance_id": None}
        client = self.client_factory()
        if client is None:
            return {**base, "enabled": False, "can_send": False,
                    "reason": "实例尚未认领官方 OC 账号；草稿仍保存在当前实例。"}
        if (client.account["issuer"], client.account["subject"]) not in actor.identity_links:
            return {**base, "enabled": True, "can_send": False,
                    "reason": "当前登录身份不是此实例绑定的官方账号；不会代替实例所有者发送。"}
        value = client.status()
        if value.get("enabled") is False:
            return {**base, "enabled": False, "can_send": False,
                    "reason": "官方分享服务尚未启用；草稿仍在当前实例，本地功能不受影响。"}
        return {
            **base, "enabled": True, "can_send": actor.interactive,
            "reason": None if actor.interactive else "最终发送需要用户在客户端或浏览器亲自确认。",
            "account": value["account"], "instance_id": client.instance_id,
        }

    def _port(self, ref: str):
        return self.projects if ref.startswith("project://") else self.team

    def _snapshot(self, ref: str, paths: list[str] | None = None) -> ResourcePackage:
        source_ref(ref)
        if ref.startswith("project://"):
            return self.projects.snapshot(ref.removeprefix("project://"), paths=paths)
        if paths is not None:
            raise ValueError("share_team_selection_is_a_member_not_arbitrary_paths")
        return self.team.snapshot(ref.removeprefix("team/"))

    def _notify(self, draft_id: str) -> None:
        emit_change(self.changes, "account", self._actor().owner_ref)

    def _authorize_draft(self, actor: SharingActor, row: dict) -> None:
        if actor.interactive:
            return
        try:
            self._port(row["source_ref"]).authorize(row["source_ref"])
        except (PermissionError, FileNotFoundError, KeyError) as error:
            raise FileNotFoundError("share_draft_not_found_in_credential_scope") from error

    def _stale_send(self, row: dict) -> bool:
        return (row["status"] == "sending"
                and (_time(self.clock()) - _time(row["updated_at"])).total_seconds() > _SEND_STALE_SECONDS)

    def _present(self, row: dict) -> dict:
        value = {key: item for key, item in row.items()
                 if key not in {"package", "intent", "selection"}}
        if self._stale_send(row):
            value.update(status="unknown", error="上次发送未取得最终回执，请核对后重试同一发送。")
        return value

    def list_drafts(self) -> dict:
        actor = self._actor()
        visible = []
        for row in self.repository.list(actor.owner_ref):
            try:
                self._authorize_draft(actor, row)
            except FileNotFoundError:
                continue
            visible.append(self._present(row))
        return {"drafts": visible}

    def get_draft(self, draft_id: str) -> dict:
        actor = self._actor()
        row = self.repository.get(actor.owner_ref, draft_id)
        self._authorize_draft(actor, row)
        return {"draft": self._present(row)}

    def export_draft_package(self, draft_id: str) -> bytes:
        actor = self._actor()
        row = self.repository.get(actor.owner_ref, draft_id)
        self._authorize_draft(actor, row)
        return read_resource_package(row["package"]).data

    def create_draft(
        self, source_ref: str, *, paths: list[str] | None = None,
        recipients: list[str] | None = None, subject: str | None = None, body: str = "",
    ) -> dict:
        actor = self._actor()
        package = self._snapshot(source_ref, paths)
        title = package.manifest["source"]["title"]
        fields = draft_fields(
            subject=subject if subject is not None else f"分享：{title}"[:160],
            body=body, recipients=[] if recipients is None else recipients,
        )
        now = self.clock()
        row = self.repository.create({
            "id": "draft_" + uuid4().hex, "owner_ref": actor.owner_ref, "revision": 1,
            "source_ref": source_ref, "source_kind": package.manifest["kind"],
            "source_title": title, **fields, "attachments": [package.attachment()],
            "selection": {"paths": paths}, "package": package.data,
            "status": "draft", "created_at": now, "updated_at": now,
            "send_intent_id": None, "intent": None, "share_id": None, "error": None,
        })
        self._notify(row["id"])
        return {"draft": self._present(row)}

    def update_draft(self, draft_id: str, expected_revision: int, **changes: object) -> dict:
        actor = self._actor()
        revision(expected_revision)
        if not changes or not set(changes) <= {"subject", "body", "recipients", "refresh_attachment"}:
            raise ValueError("share_draft_update_fields_invalid")
        row = self.repository.get(actor.owner_ref, draft_id)
        self._authorize_draft(actor, row)
        if row["status"] not in {"draft", "failed"}:
            raise SharingConflictError("share_draft_is_frozen_or_send_outcome_unknown")
        fields = draft_fields(
            subject=changes.get("subject", row["subject"]),
            body=changes.get("body", row["body"]),
            recipients=changes.get("recipients", row["recipients"]),
        )
        refresh = changes.get("refresh_attachment", False)
        if type(refresh) is not bool:
            raise ValueError("share_refresh_attachment_must_be_boolean")
        if refresh:
            package = self._snapshot(row["source_ref"], row["selection"]["paths"])
            fields.update(package=package.data, attachments=[package.attachment()],
                          source_title=package.manifest["source"]["title"])
        updated = self.repository.update(
            actor.owner_ref, draft_id, expected_revision, **fields, updated_at=self.clock(),
            status="draft", error=None, send_intent_id=None, intent=None, share_id=None,
        )
        self._notify(draft_id)
        return {"draft": self._present(updated)}

    def delete_draft(self, draft_id: str, expected_revision: int) -> dict:
        actor = self._actor()
        self._authorize_draft(actor, self.repository.get(actor.owner_ref, draft_id))
        self.repository.delete(actor.owner_ref, draft_id, revision(expected_revision))
        self._notify(draft_id)
        return {"deleted": True}

    def read_draft_file(self, draft_id: str, path: str) -> dict:
        actor = self._actor()
        row = self.repository.get(actor.owner_ref, draft_id)
        self._authorize_draft(actor, row)
        package = read_resource_package(row["package"])
        if path not in package.files:
            raise FileNotFoundError("share_draft_attachment_file_not_found")
        raw = package.files[path]
        truncated = len(raw) > 1024 * 1024
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            content = base64.b64encode(raw[:1024 * 1024]).decode("ascii")
            encoding = "base64"
        else:
            content = text if not truncated else raw[:1024 * 1024].decode("utf-8", errors="ignore")
            encoding = "utf-8"
        return {
            "path": path, "size": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
            "content": content, "encoding": encoding, "truncated": truncated,
            "editable": encoding == "utf-8" and not truncated and row["status"] in {"draft", "failed"},
            "draft_revision": row["revision"],
        }

    def edit_draft_file(self, draft_id: str, expected_revision: int, path: str, body: str) -> dict:
        actor = self._actor()
        revision(expected_revision)
        row = self.repository.get(actor.owner_ref, draft_id)
        self._authorize_draft(actor, row)
        if row["status"] not in {"draft", "failed"}:
            raise SharingConflictError("share_draft_is_frozen_or_send_outcome_unknown")
        if not isinstance(body, str) or "\x00" in body or len(body.encode("utf-8")) > 1024 * 1024:
            raise ValueError("share_draft_file_edit_requires_bounded_text")
        package = read_resource_package(row["package"])
        if path not in package.files:
            raise FileNotFoundError("share_draft_attachment_file_not_found")
        try:
            original = package.files[path].decode("utf-8")
        except UnicodeDecodeError as error:
            raise ValueError("share_draft_binary_not_text_editable") from error
        if original == body:
            if row["revision"] != expected_revision:
                raise SharingConflictError("share_draft_revision_conflict")
            return {"draft": self._present(row)}
        manifest = package.manifest
        files = dict(package.files)
        files[path] = body.encode("utf-8")
        if b"PRIVATE KEY-----" in files[path] and b"-----BEGIN " in files[path]:
            raise ValueError("share_private_key_refused")
        metadata = {**manifest["metadata"],
                    "draft_edits": sorted(set(manifest["metadata"].get("draft_edits", ())) | {path})}
        edited = build_resource_package(
            kind=manifest["kind"], source=manifest["source"],
            metadata=metadata, files=files, created_at=self.clock(),
            dependencies=manifest["dependencies"], excluded=manifest["excluded"],
        )
        updated = self.repository.update(
            actor.owner_ref, draft_id, expected_revision,
            package=edited.data, attachments=[edited.attachment()], status="draft",
            intent=None, send_intent_id=None, share_id=None, error=None, updated_at=self.clock(),
        )
        self._notify(draft_id)
        return {"draft": self._present(updated)}

    def send_draft(
        self, draft_id: str, expected_revision: int, confirmed_digest: str,
        *, expires_in_days: int | None = None,
    ) -> dict:
        actor = self._actor()
        if not actor.interactive:
            raise PermissionError("only_an_interactive_human_session_can_send")
        revision(expected_revision)
        client = self._client(actor)
        row = self.repository.get(actor.owner_ref, draft_id)
        package = read_resource_package(row["package"])
        if confirmed_digest != package.digest:
            raise SharingConflictError("share_reviewed_attachment_digest_conflict")
        intent = row["intent"]
        if row["status"] == "sent" and intent is not None:
            if expected_revision not in {row["revision"], intent["draft_revision"]}:
                raise SharingConflictError("share_draft_revision_conflict")
            return {"draft": self._present(row), "replayed": True}
        if row["revision"] != expected_revision:
            raise SharingConflictError("share_draft_revision_conflict")
        if row["status"] == "sending" and not self._stale_send(row):
            raise SharingConflictError("share_send_in_progress_recheck_status")
        if not row["recipients"]:
            raise ValueError("share_recipient_required")
        if expires_in_days is not None and (type(expires_in_days) is not int or not 1 <= expires_in_days <= 30):
            raise ValueError("share_expiry_must_be_1_to_30_days")
        self._port(row["source_ref"]).authorize(row["source_ref"])
        if intent is None:
            intent = {
                "intent_id": "send_" + uuid4().hex, "draft_revision": row["revision"],
                "expires_in_days": expires_in_days or 7,
            }
        elif expires_in_days is not None and expires_in_days != intent["expires_in_days"]:
            raise SharingConflictError("share_send_settings_conflict")
        claimed = self.repository.update(
            actor.owner_ref, draft_id, expected_revision, status="sending", error=None,
            send_intent_id=intent["intent_id"], intent=intent, updated_at=self.clock(),
        )
        self._notify(draft_id)
        try:
            previous = client.send_status(intent["intent_id"])
            if previous["state"] == "accepted":
                item = previous.get("item")
                if (not isinstance(item, dict) or item.get("package_digest") != package.digest
                        or item.get("intent_id") != intent["intent_id"]
                        or item.get("sender_account_id") != client.account["owner_id"]):
                    raise SharingTransportError("official_send_receipt_conflict", uncertain=True)
                result = {"item": item, "replayed": True}
            else:
                result = client.send({
                    **intent, "draft_id": draft_id, "subject": row["subject"], "body": row["body"],
                    "recipients": row["recipients"], "package_digest": package.digest,
                    "package_base64": base64.b64encode(package.data).decode("ascii"),
                    "human_confirmation": {
                        "draft_revision": intent["draft_revision"],
                        "package_digest": package.digest, "confirmed_at": self.clock(),
                    },
                })
        except SharingTransportError as error:
            failed = self.repository.update(
                actor.owner_ref, draft_id, claimed["revision"],
                status="unknown" if error.uncertain or row["status"] in {"unknown", "sending"} else "failed",
                error=str(error)[:500], updated_at=self.clock(),
            )
            self._notify(failed["id"])
            _LOG.warning("official sharing send incomplete: draft=%s outcome=%s",
                         draft_id, failed["status"])
            raise
        try:
            updated = self.repository.update(
                actor.owner_ref, draft_id, claimed["revision"], status="sent",
                share_id=result["item"]["id"], error=None, updated_at=self.clock(),
            )
        except (RuntimeError, OSError) as error:
            _LOG.exception("official share accepted but local receipt write failed: draft=%s", draft_id)
            raise SharingCommittedError(
                "official_share_accepted_local_receipt_pending",
                result={"kind": "share", "share_id": result["item"]["id"],
                        "intent_id": intent["intent_id"]},
            ) from error
        self._notify(draft_id)
        return {"draft": self._present(updated), **result}

    def mailbox(self, folder: str, cursor: str | None = None) -> dict:
        actor = self._actor()
        if not actor.interactive:
            raise PermissionError("platform_sharing_mailbox_requires_an_interactive_human_session")
        if folder not in {"inbox", "sent"}:
            raise ValueError("share_mailbox_folder_invalid")
        client = self._client(actor)
        value = client.mailbox(folder, cursor)
        return {**value, "items": [
            {**item, "local": self._local_receipt(actor, client, item["id"])}
            for item in value["items"]
        ]}

    def get_item(self, share_id: str) -> dict:
        actor = self._actor()
        if not actor.interactive:
            raise PermissionError("platform_sharing_mailbox_requires_an_interactive_human_session")
        client = self._client(actor)
        value = client.item(share_id)
        return {"item": {**value["item"], "local": self._local_receipt(actor, client, share_id)}}

    def _local_receipt(self, actor: SharingActor, client: OfficialSharing, share_id: str) -> dict:
        receipt = self.repository.origin_receipt(actor.owner_ref, "share", share_id)
        if receipt is None:
            return {"state": "not_downloaded", "instance_id": client.instance_id,
                    "preview_id": None, "result": None, "preview_expired": False}
        result = receipt["result"]
        state = {
            "ready": "downloaded", "applying": "unconfirmed", "applied": "imported", "failed": "failed",
        }[receipt["state"]]
        if result is not None and result.get("status") == "partial":
            state = "partial"
        expired = _time(receipt["expires_at"]) <= _time(self.clock())
        summary = ({key: value for key, value in result.items()
                    if key in {"kind", "status", "project_ref", "revision", "message"}}
                   if result is not None else None)
        return {
            "state": state, "instance_id": client.instance_id,
            "preview_id": receipt["id"], "result": summary,
            "preview_expired": expired, "package_digest": receipt["package_digest"],
        }

    def revoke(self, share_id: str) -> dict:
        actor = self._actor()
        if not actor.interactive:
            raise PermissionError("only_an_interactive_human_session_can_revoke_a_share")
        return self._client(actor).revoke(share_id)

    def _preview(
        self, package: ResourcePackage, *, target_slug: str | None = None,
        origin: dict[str, str] | None = None,
    ) -> dict:
        actor = self._actor()
        port = self.projects if package.manifest["kind"] == "project" else self.team
        plan = port.preview(package, target_slug=target_slug)
        plan = {**plan, "_origin": origin, "_package_digest": package.digest}
        preview_id = "preview_" + uuid4().hex
        encoded = json.dumps(
            {"package": package.digest, "plan": plan, "owner": actor.owner_ref, "id": preview_id},
            ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        ).encode()
        digest = hashlib.sha256(encoded).hexdigest()
        now = self.clock()
        expiry = (_time(now) + timedelta(minutes=30)).isoformat().replace("+00:00", "Z")
        self.repository.create_preview({
            "id": preview_id, "owner_ref": actor.owner_ref, "digest": digest,
            "package": package.data, "plan": plan, "created_at": now, "expires_at": expiry,
        })
        return {"preview": {
            **{key: value for key, value in plan.items()
               if key != "declaration" and not key.startswith("_")},
            "id": preview_id, "digest": digest, "expires_at": expiry,
        }}

    def import_preview(self, share_id: str, target_slug: str | None = None) -> dict:
        actor = self._actor()
        if not actor.interactive:
            raise PermissionError("platform_sharing_mailbox_requires_an_interactive_human_session")
        previous = self.repository.origin_receipt(actor.owner_ref, "share", share_id)
        if previous is not None:
            result = previous["result"]
            if previous["state"] == "applied" and (
                target_slug is None or result is None or result.get("project_ref") == f"project://{target_slug}"
            ):
                return self.read_import_preview(previous["id"])
            if previous["state"] == "applying":
                raise SharingConflictError("share_import_already_applying_inspect_the_existing_preview")
        client = self._client(actor)
        item = client.item(share_id)["item"]
        package = read_resource_package(client.package(share_id))
        if package.digest != item["package_digest"]:
            raise ValueError("share_download_does_not_match_envelope")
        return self._preview(
            package, target_slug=target_slug, origin={"kind": "share", "id": share_id},
        )

    def read_import_preview(self, preview_id: str) -> dict:
        actor = self._actor()
        if not actor.interactive:
            raise PermissionError("platform_sharing_import_preview_requires_an_interactive_human_session")
        value = self.repository.get_preview(actor.owner_ref, preview_id)
        plan = {key: item for key, item in value["plan"].items()
                if key != "declaration" and not key.startswith("_")}
        if value["state"] != "ready":
            plan.update(can_commit=False, conflicts=[*plan["conflicts"],
                                                    f"local_import_{value['state']}"])
        elif _time(value["expires_at"]) <= _time(self.clock()):
            plan.update(can_commit=False, conflicts=[*plan["conflicts"], "local_import_preview_expired"])
        return {"preview": {
            **plan, "id": value["id"], "digest": value["digest"],
            "expires_at": value["expires_at"], "result": value["result"],
        }}

    def catalog(self, query: str = "", harness: str = "") -> dict:
        self._actor()
        return self.experts.list(query=query, harness=harness)

    def catalog_preview(self, entry_id: str) -> dict:
        self._actor()
        return self._preview(
            self.experts.package(entry_id), origin={"kind": "catalog", "id": entry_id},
        )

    def import_commit(self, preview_id: str, expected_digest: str) -> dict:
        actor = self._actor()
        if not actor.interactive:
            raise PermissionError("only_an_interactive_human_session_can_accept_an_import")
        preview = self.repository.get_preview(actor.owner_ref, preview_id)
        if expected_digest != preview["digest"]:
            raise SharingConflictError("share_import_review_digest_conflict")
        if preview["state"] in {"applied", "failed"} and preview["result"] is not None:
            return {"result": preview["result"], "replayed": True}
        if not preview["plan"]["can_commit"]:
            raise SharingConflictError("share_import_has_unresolved_conflicts")
        now = self.clock()
        if _time(preview["expires_at"]) <= _time(now):
            raise SharingConflictError("share_import_preview_expired")
        claimed = self.repository.claim_preview(actor.owner_ref, preview_id, expected_digest, now)
        package = read_resource_package(claimed["package"])
        port = self.projects if package.manifest["kind"] == "project" else self.team
        result = None
        try:
            scope = ([f"projects/{claimed['plan']['target_slug']}"]
                     if package.manifest["kind"] == "project" else ["team"])
            batch = (self.group_changes(
                intent=f"导入分享：{package.manifest['source']['title']}",
                scope=scope, source="account-sharing-import",
            ) if self.group_changes is not None else nullcontext())
            with batch as operation:
                result = port.commit(package, claimed["plan"])
                if operation is not None:
                    result = {**result, "operation_ref": operation.get("ref")}
                if result["status"] == "partial":
                    raise _PartialOwnerImport(result)
        except _PartialOwnerImport as error:
            result = error.result
        except (ValueError, RuntimeError, OSError, PermissionError) as error:
            self.repository.finish_preview(
                actor.owner_ref, preview_id, result=result,
                error=f"{type(error).__name__}: {error}"[:500],
            )
            _LOG.exception("share import failed: preview=%s", preview_id)
            if result is not None or getattr(error, "committed", False):
                raise SharingCommittedError(
                    "share_import_has_committed_changes_inspect_the_same_target",
                    result=result,
                ) from error
            raise
        try:
            self.repository.finish_preview(
                actor.owner_ref, preview_id, result=result,
                error=result.get("message") if result["status"] == "partial" else None,
            )
        except (RuntimeError, OSError) as error:
            _LOG.exception("share import applied but local receipt write failed: preview=%s", preview_id)
            raise SharingCommittedError(
                "share_import_applied_receipt_pending_inspect_target_before_retry",
                result=result,
            ) from error
        emit_change(self.changes, package.manifest["kind"], result.get(
            "project_ref", package.manifest["source"]["ref"],
        ))
        return {"result": result}


__all__ = ["AccountSharing"]
