"""Adapter over immutable releases built by the external Distribution toolchain."""

from distribution.bundle.service import ReleaseCatalog, render_launcher, render_windows_launcher
from distribution.bundle.setup import setup_contract


class PrebuiltReleaseCatalog:
    def __init__(self, catalog: ReleaseCatalog | None = None) -> None:
        self.catalog = catalog or ReleaseCatalog.repository_default()

    def manifest(self, target: str, channel: str) -> bytes:
        return self.catalog.resolve(target, channel=channel).manifest_bytes

    def artifact(self, digest: str) -> bytes:
        return self.catalog.by_digest(digest).artifact_bytes()

    def bundle(self, target: str, manifest: bool) -> bytes:
        release = self.catalog.resolve(target)
        return release.manifest_bytes if manifest else release.artifact_bytes()

    def setup_contract(self, origin: str) -> dict:
        return setup_contract(origin)


class ShellLauncherRenderer:
    def setup_contract(self, origin: str) -> dict:
        return setup_contract(origin)

    def render(self, base_url: str) -> bytes:
        return render_launcher(base_url=base_url)

    def render_windows(self, base_url: str, agent: str = "mcp") -> bytes:
        return render_windows_launcher(base_url=base_url, default_agent=agent)


__all__ = ["PrebuiltReleaseCatalog", "ShellLauncherRenderer"]
