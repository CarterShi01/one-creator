"""The product-facing control for a Linux private-center update.

The App never runs a privileged command and cannot choose update bytes.  It
only creates a marker in the installation-owned request directory.  A root
systemd path unit reacts to that marker and runs the fixed-origin, pinned-key
updater from :mod:`deployment.native.server`.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any, Protocol

from oc_app.kernel.permissions import require_permission
from oc_app.platform.change_emission import emit_change
from oc_app.platform.resource_changes import ChangePublisher
from storage.adapters.filesystem import DirectoryBoundary, UnsafePath
from storage.files import FileConflict, atomic_replace_at

SCHEMA = "oc.instance-update/1"
UPDATE_MANAGE = "account.manage"
PHASES = frozenset({
    "idle", "requested", "checking", "downloading", "preparing", "restarting",
    "rolling_back", "rolled_back", "ready", "failed",
})


class UpdateActor(Protocol):
    founder: bool
    permissions: Iterable[str]


class UpdateRejected(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


class InstanceUpdate:
    def __init__(
        self,
        update_root: Path | None,
        *,
        actor: Callable[[], UpdateActor],
        current_release: str | None = None,
        changes: ChangePublisher | None = None,
    ) -> None:
        self.update_root = update_root
        self._actor = actor
        self.current_release = current_release
        self.changes = changes

    @classmethod
    def from_environment(cls, *, actor: Callable[[], UpdateActor],
                         changes: ChangePublisher | None = None) -> "InstanceUpdate":
        raw_root = os.environ.get("OC_SERVER_UPDATE_ROOT", "").strip()
        return cls(
            Path(raw_root) if raw_root else None,
            actor=actor,
            current_release=os.environ.get("CONTEXTOCTOPUS_RELEASE_VERSION") or None,
            changes=changes,
        )

    @staticmethod
    def _may_manage(actor: UpdateActor) -> bool:
        return bool(actor.founder) or UPDATE_MANAGE in frozenset(actor.permissions)

    @property
    def request_path(self) -> Path:
        assert self.update_root is not None
        return self.request_root / "check"

    @property
    def request_root(self) -> Path:
        assert self.update_root is not None
        return self.update_root / "requests"

    @property
    def status_path(self) -> Path:
        assert self.update_root is not None
        return self.update_root / "status.json"

    def _receipt(self) -> dict[str, Any]:
        if self.update_root is None:
            return {}
        try:
            document = json.loads(self.status_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            return {"phase": "failed", "error": "更新状态暂时不可读。"}
        if not isinstance(document, dict) or document.get("schema") != \
                "contextoctopus.server-update/1":
            return {"phase": "failed", "error": "更新状态格式不兼容。"}
        phase = document.get("phase")
        if phase not in PHASES:
            return {"phase": "failed", "error": "更新状态格式不兼容。"}
        return {
            name: document.get(name) for name in (
                "phase", "percent", "candidate_release", "rollback_release",
                "updated_at", "error", "updated",
            )
        }

    def _view(self, actor: UpdateActor, **extra: Any) -> dict[str, Any]:
        managed = self.update_root is not None
        receipt = self._receipt()
        phase = receipt.get("phase") or "idle"
        if managed and self.request_path.exists() and phase not in {
                "checking", "downloading", "preparing", "restarting", "rolling_back"}:
            phase = "requested"
        release = self.current_release
        return {
            "schema": SCHEMA,
            "managed": managed,
            "automatic": managed,
            "current_release": release,
            "current_version": release.split("-", 1)[0] if release else None,
            **receipt,
            "phase": phase,
            "can_update": managed and self._may_manage(actor),
            **extra,
        }

    def status(self) -> dict[str, Any]:
        return self._view(self._actor())

    def request(self) -> dict[str, Any]:
        actor = self._actor()
        if not actor.founder:
            require_permission(actor.permissions, UPDATE_MANAGE)
        if self.update_root is None:
            raise UpdateRejected("unmanaged", "这个 OC 不由 Linux 云端安装器管理更新。")
        try:
            boundary = DirectoryBoundary(self.request_root)
        except (OSError, UnsafePath, NotImplementedError):
            raise UpdateRejected("request_unavailable", "更新服务尚未准备好，请重新运行官方安装程序。")
        try:
            with boundary.open_dir() as request_fd:
                atomic_replace_at(
                    request_fd,
                    "check",
                    b"check-official-release\n",
                    mode=0o600,
                    max_bytes=64,
                )
        except (OSError, UnsafePath, FileConflict, NotImplementedError) as error:
            raise UpdateRejected("request_failed", "没有成功提交更新请求，请稍后重试。") from error
        emit_change(self.changes, "system", "system://update", scope={
            "read_path": "/v1/system/update", "aggregate": True,
        })
        return self._view(actor, requested=True)


__all__ = ["InstanceUpdate", "SCHEMA", "UpdateRejected"]
