from dataclasses import dataclass

from ..api import DistributionActor, DistributionPayload
from ..domain import normalize_receipt, require_read
from .ports import AuditSink, LauncherRenderer, ReleaseCatalog


@dataclass(slots=True)
class DistributionApplication:
    releases: ReleaseCatalog
    launcher_renderer: LauncherRenderer
    audit: AuditSink

    def launcher(self, base_url: str) -> DistributionPayload:
        return DistributionPayload(self.launcher_renderer.render(base_url),
                                   "text/x-shellscript; charset=utf-8")

    def manifest(self, target: str, channel: str,
                 actor: DistributionActor) -> DistributionPayload:
        require_read(actor)
        return DistributionPayload(self.releases.manifest(target, channel), "application/json")

    def artifact(self, digest: str, actor: DistributionActor) -> DistributionPayload:
        require_read(actor)
        return DistributionPayload(self.releases.artifact(digest), "application/gzip")

    def bundle(self, target: str, manifest: bool,
               actor: DistributionActor) -> DistributionPayload:
        require_read(actor)
        return DistributionPayload(self.releases.bundle(target, manifest),
                                   "application/json" if manifest else "application/gzip")

    def append_receipt(self, command: dict, actor: DistributionActor) -> dict:
        return self.audit.append(normalize_receipt(command, actor))


__all__ = ["DistributionApplication"]
