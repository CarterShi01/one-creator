"""Stable, transport-free access to prebuilt Distribution releases.

This module is the seam shared by the temporary standalone compatibility
server and OC App's permanent REST facade.  It never builds a release in a
request path and it never owns identity.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import tarfile
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from distribution.resolve.release_resolver import validate_bootstrap_source

MAX_ARTIFACT_BYTES = 128 * 1024 * 1024
TARGETS: Mapping[str, tuple[str, str]] = {
    "cc": ("claude-code", "distribution"),
    "claude-code": ("claude-code", "distribution"),
    "codex": ("codex", "distribution"),
    "claude-code-architecture": ("claude-code-architecture", "distribution"),
    "codex-architecture": ("codex-architecture", "distribution"),
    "client": ("client", "distribution"),
    "omnigent-runtime": ("omnigent-runtime", "distribution"),
}


class ReleaseNotFound(LookupError):
    pass


class ReleaseCorrupt(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class Release:
    target: str
    manifest_path: Path
    artifact_path: Path
    manifest_bytes: bytes
    artifact_digest: str

    def artifact_bytes(self) -> bytes:
        size = self.artifact_path.stat().st_size
        if size > MAX_ARTIFACT_BYTES:
            raise ReleaseCorrupt(f"artifact exceeds {MAX_ARTIFACT_BYTES} bytes")
        value = self.artifact_path.read_bytes()
        if len(value) > MAX_ARTIFACT_BYTES:
            raise ReleaseCorrupt(f"artifact exceeds {MAX_ARTIFACT_BYTES} bytes")
        actual = "sha256:" + hashlib.sha256(value).hexdigest()
        if actual != self.artifact_digest:
            raise ReleaseCorrupt("artifact digest does not match manifest")
        manifest = json.loads(self.manifest_bytes)
        if "bootstrap_source" in manifest:
            self._verify_bootstrap_package(value, manifest)
        return value

    def _verify_bootstrap_package(self, value: bytes, manifest: dict) -> None:
        try:
            with tarfile.open(fileobj=io.BytesIO(value), mode="r:gz") as archive:
                members = [item for item in archive if item.name == "package.json"]
                if (len(members) != 1 or not members[0].isfile()
                        or members[0].size > 1024 * 1024):
                    raise ReleaseCorrupt("artifact has no bounded unique package manifest")
                stream = archive.extractfile(members[0])
                if stream is None:
                    raise ReleaseCorrupt("artifact package manifest is unreadable")
                with stream:
                    package = json.load(stream)
        except (tarfile.TarError, OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ReleaseCorrupt("artifact package manifest is invalid") from error
        if (not isinstance(package, dict)
                or package.get("schema") != "oc.distribution-package/2"
                or package.get("target") != manifest.get("target")
                or package.get("release_digest") != manifest.get("version")
                or package.get("installation_plan_digest") != manifest.get("installation_plan_digest")
                or package.get("bootstrap_source") != manifest["bootstrap_source"]
                or package.get("mcp_servers") != [manifest["bootstrap_source"]["server_ref"]]):
            raise ReleaseCorrupt("artifact and manifest bootstrap versions differ")


class ReleaseCatalog:
    """Resolve immutable release files beneath two fixed, configured roots."""

    def __init__(self, distribution_releases: Path) -> None:
        self.distribution_releases = distribution_releases.resolve()
        self.targets = dict(TARGETS)

    @classmethod
    def repository_default(cls) -> "ReleaseCatalog":
        repository = Path(__file__).resolve().parents[2]
        return cls(repository / "distribution" / ".gen" / "releases")

    def resolve(self, target: str, *, channel: str = "stable") -> Release:
        if channel != "stable":
            raise ReleaseNotFound("only the stable channel exists")
        normalized = str(target or "").strip().lower()
        try:
            name, _owner = self.targets[normalized]
        except KeyError:
            raise ReleaseNotFound("unknown distribution target") from None
        manifest = self.distribution_releases / f"{name}.manifest.json"
        artifact = self.distribution_releases / f"{name}.tar.gz"
        if not manifest.is_file() or not artifact.is_file():
            raise ReleaseNotFound("release has not been built")
        try:
            raw = manifest.read_bytes()
            document = json.loads(raw)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ReleaseCorrupt("release manifest is invalid") from error
        digest = document.get("tar_digest") if isinstance(document, dict) else None
        if not isinstance(digest, str) or re.fullmatch(r"sha256:[0-9a-f]{64}", digest) is None:
            raise ReleaseCorrupt("release manifest has no valid tar_digest")
        expected_tar = f"{name}.tar.gz"
        if document.get("tar") != expected_tar:
            raise ReleaseCorrupt("release manifest names an unexpected artifact")
        if "bootstrap_source" in document:
            try:
                validate_bootstrap_source(document["bootstrap_source"])
            except ValueError as error:
                raise ReleaseCorrupt("release manifest bootstrap source is invalid") from error
            if (document.get("schema") != "oc.bundle/2"
                    or document.get("target") != name.removesuffix("-architecture")
                    or document["bootstrap_source"]["profile"] != (
                        "architecture" if name.endswith("-architecture") else "runtime")):
                raise ReleaseCorrupt("release manifest bootstrap target differs")
        return Release(name, manifest, artifact, raw, digest)

    def by_digest(self, digest: str) -> Release:
        normalized = str(digest or "").strip().lower()
        if re.fullmatch(r"sha256:[0-9a-f]{64}", normalized) is None:
            raise ReleaseNotFound("invalid artifact digest")
        # Bounded enumeration over a closed target registry; filenames never
        # come from the request, which makes path traversal structurally absent.
        seen: set[str] = set()
        for target in self.targets:
            canonical = self.targets[target][0]
            if canonical in seen:
                continue
            seen.add(canonical)
            try:
                release = self.resolve(target)
            except ReleaseNotFound:
                continue
            if release.artifact_digest == normalized:
                return release
        raise ReleaseNotFound("artifact digest is unknown")


def render_launcher(*, base_url: str, source: bytes | None = None) -> bytes:
    """Stamp one public OC App base URL into the minimal launcher."""

    base = str(base_url or "").rstrip("/")
    if not base.startswith(("http://", "https://")):
        raise ValueError("launcher base_url must be an absolute HTTP(S) URL")
    if source is None:
        source = (Path(__file__).resolve().parents[1] / "cli" / "oc").read_bytes()
    text = source.decode("utf-8")
    text = text.replace("__OC_APP_BASE_URL__", base)
    text = text.replace("__OC_SRC_URL__", base + "/v1/bootstrap/oc")
    return text.encode("utf-8")


def render_windows_launcher(*, base_url: str, default_agent: str = "mcp",
                            source: bytes | None = None) -> bytes:
    """Stamp one public OC App base URL into the native Windows launcher."""

    if default_agent not in {"claude", "codex", "mcp"}:
        raise ValueError("Windows launcher agent must be claude, codex or mcp")
    base = str(base_url or "").rstrip("/")
    if not base.startswith(("http://", "https://")):
        raise ValueError("launcher base_url must be an absolute HTTP(S) URL")
    if any(character in base for character in "\"'`$\r\n\t "):
        raise ValueError("Windows launcher base_url contains an unsafe character")
    if source is None:
        source = (Path(__file__).resolve().parents[1] / "cli" / "oc.ps1").read_bytes()
    text = source.decode("utf-8")
    text = text.replace("__OC_APP_BASE_URL__", base)
    source_name = {
        "claude": "oc.ps1",
        "codex": "oc-codex.ps1",
        "mcp": "oc-mcp.ps1",
    }[default_agent]
    text = text.replace("__OC_PS_SRC_URL__", base + "/v1/bootstrap/" + source_name)
    text = text.replace("__OC_DEFAULT_AGENT__", default_agent)
    return text.encode("utf-8")


__all__ = [
    "MAX_ARTIFACT_BYTES", "Release", "ReleaseCatalog", "ReleaseCorrupt",
    "ReleaseNotFound", "TARGETS", "render_launcher", "render_windows_launcher",
]
