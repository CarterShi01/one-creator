"""Stable, transport-free access to prebuilt Distribution releases.

This module is the seam shared by the temporary standalone compatibility
server and OC App's permanent REST facade.  It never builds a release in a
request path and it never owns identity.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping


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
MOCK_TARGETS: Mapping[str, tuple[str, str]] = {
    "hermes": ("hermes", "distribution"),
    "hermes-architecture": ("hermes-architecture", "distribution"),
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
        actual = "sha256:" + hashlib.sha256(value).hexdigest()
        if actual != self.artifact_digest:
            raise ReleaseCorrupt("artifact digest does not match manifest")
        return value


class ReleaseCatalog:
    """Resolve immutable release files beneath two fixed, configured roots."""

    def __init__(self, distribution_releases: Path, *, include_mock: bool = False) -> None:
        self.distribution_releases = distribution_releases.resolve()
        self.targets = {**TARGETS, **(MOCK_TARGETS if include_mock else {})}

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
        if not isinstance(digest, str) or not digest.startswith("sha256:") or len(digest) != 71:
            raise ReleaseCorrupt("release manifest has no valid tar_digest")
        expected_tar = f"{name}.tar.gz"
        if document.get("tar") != expected_tar:
            raise ReleaseCorrupt("release manifest names an unexpected artifact")
        return Release(name, manifest, artifact, raw, digest)

    def by_digest(self, digest: str) -> Release:
        normalized = str(digest or "").strip().lower()
        if not normalized.startswith("sha256:") or len(normalized) != 71:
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
