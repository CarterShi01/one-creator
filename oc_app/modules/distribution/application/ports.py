from typing import Protocol


class ReleaseCatalog(Protocol):
    def manifest(self, target: str, channel: str) -> bytes: ...
    def artifact(self, digest: str) -> bytes: ...
    def bundle(self, target: str, manifest: bool) -> bytes: ...


class LauncherRenderer(Protocol):
    def render(self, base_url: str) -> bytes: ...


class AuditSink(Protocol):
    def append(self, receipt: dict) -> dict: ...


__all__ = ["AuditSink", "LauncherRenderer", "ReleaseCatalog"]
