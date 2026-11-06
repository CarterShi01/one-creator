"""The single private state layout owned by the OC Client."""

from __future__ import annotations

import os
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class ClientLayout:
    root: Path

    @classmethod
    def resolve(cls, root: str | Path | None = None) -> "ClientLayout":
        configured = root or os.environ.get("OC_CLIENT_HOME")
        target = Path(configured).expanduser() if configured else Path.home() / ".oc" / "client"
        return cls(target.resolve())

    @property
    def adoption_checkpoints(self) -> Path:
        return self.root / "checkpoints" / "adoption"

    @property
    def adoption_outbox(self) -> Path:
        return self.root / "outbox" / "adoption"

    @property
    def binding_transactions(self) -> Path:
        return self.root / "transactions" / "project-binding"

    @property
    def migration_receipts(self) -> Path:
        return self.root / "receipts" / "migration"

    def ensure(self) -> "ClientLayout":
        for directory in (
            self.root,
            self.adoption_checkpoints,
            self.adoption_outbox,
            self.binding_transactions,
            self.migration_receipts,
        ):
            directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            os.chmod(directory, 0o700)
        return self


def atomic_private_write(path: Path, body: bytes, *, private_parent: bool = True) -> None:
    """Replace one Client-owned state file with mode 0600."""

    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if private_parent:
        os.chmod(path.parent, 0o700)
    temporary = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(body)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        os.chmod(path, 0o600)
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass


@contextmanager
def credential_lock(layout: ClientLayout):
    """Serialize Client credential edits on Linux/macOS (Windows uses WSL)."""
    import fcntl

    path = layout.root / "credentials" / ".lock"
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "rb") as stream:
        os.fchmod(stream.fileno(), 0o600)
        fcntl.flock(stream, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)


__all__ = ["ClientLayout", "atomic_private_write", "credential_lock"]
