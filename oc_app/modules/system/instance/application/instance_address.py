"""How this OC is reached, shown and changed from inside the product.

A private-cloud OC is reached at the server's public IP or at a domain the
person owns.  The address itself belongs to Deployment (it decides the HTTPS
certificate and every origin the runtime signs); this facade is the product's
window onto it.  A local OC has no public address and nothing to change here.

Changing the address restarts the runtime on the new address, so the request
is only *recorded* by this call and applied by the supervisor a moment later,
after this response has been sent.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any, Protocol

from oc_app.kernel.permissions import require_permission
from oc_app.platform.change_emission import emit_change
from oc_app.platform.resource_changes import ChangePublisher

SCHEMA = "oc.instance-address/1"
ADDRESS_MANAGE = "account.manage"


class AddressActor(Protocol):
    founder: bool
    permissions: Iterable[str]


def _deployment_read(instance_root: Path) -> dict[str, Any]:
    # Imported lazily: an OC App that is not run by the native runtime (tests,
    # development) composes without Deployment.
    from deployment.native import control

    return control.address_info(instance_root)


def _deployment_change(instance_root: Path, public_host: str,
                       acknowledge_mismatch: bool) -> dict[str, Any]:
    from deployment.native import control

    try:
        return control.request_address_change(
            instance_root, public_host, acknowledge_mismatch=acknowledge_mismatch)
    except control.NativeError as error:
        raise AddressRejected(error.code, error.message) from error


class AddressRejected(ValueError):
    """The requested address cannot be used; the message is for the person."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


class InstanceAddress:
    def __init__(
        self,
        instance_root: Path | None,
        *,
        actor: Callable[[], AddressActor],
        read: Callable[[Path], dict[str, Any]] = _deployment_read,
        change: Callable[[Path, str, bool], dict[str, Any]] = _deployment_change,
        changes: ChangePublisher | None = None,
    ) -> None:
        self.instance_root = instance_root
        self._actor = actor
        self._read = read
        self._change = change
        self.changes = changes

    @classmethod
    def from_environment(cls, *, actor: Callable[[], AddressActor],
                         changes: ChangePublisher | None = None) -> "InstanceAddress":
        raw_root = os.environ.get("CONTEXTOCTOPUS_INSTANCE_ROOT", "").strip()
        return cls(Path(raw_root) if raw_root else None, actor=actor, changes=changes)

    @staticmethod
    def _may_manage(actor: AddressActor) -> bool:
        return bool(actor.founder) or ADDRESS_MANAGE in frozenset(actor.permissions)

    def _view(self, info: dict[str, Any] | None, actor: AddressActor,
              **extra: Any) -> dict[str, Any]:
        if info is None:
            return {"schema": SCHEMA, "managed": False, "placement": None,
                    "public_host": None, "address_kind": None, "origin": None,
                    "pending_host": None,
                    "certificate": None, "last_change": None, "can_change": False}
        return {
            "schema": SCHEMA,
            "managed": True,
            **{name: info.get(name) for name in (
                "placement", "public_host", "address_kind", "origin",
                "pending_host", "certificate", "last_change")},
            "can_change": info.get("placement") == "private-cloud" and self._may_manage(actor),
            **extra,
        }

    def status(self) -> dict[str, Any]:
        # Resolving the caller is the access check: the composition refuses a
        # product workload credential here, before anything is read.
        actor = self._actor()
        if self.instance_root is None:
            return self._view(None, actor)
        return self._view(self._read(self.instance_root), actor)

    def change(self, public_host: str, acknowledge_mismatch: bool = False) -> dict[str, Any]:
        actor = self._actor()
        if not actor.founder:
            require_permission(actor.permissions, ADDRESS_MANAGE)
        if self.instance_root is None:
            raise AddressRejected("unmanaged", "这个 OC 不是由安装包运行的，无法在这里修改访问地址。")
        if not isinstance(public_host, str) or not isinstance(acknowledge_mismatch, bool):
            raise TypeError("public_host must be a string")
        info = self._change(self.instance_root, public_host, acknowledge_mismatch)
        if info.get("changed"):
            emit_change(self.changes, "system", "system://address", scope={
                "read_path": "/v1/system/address", "aggregate": True,
            })
        return self._view(info, actor, changed=bool(info.get("changed")))


__all__ = ["AddressRejected", "InstanceAddress", "SCHEMA"]
