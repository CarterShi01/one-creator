"""Single OC Client authority for endpoint and workload credentials.

Machine-side components name the workload they are acting as.  They never read
the historical catch-all ``access-token`` directly; that file is accepted only
as a migration fallback while v2 installations are upgraded.
"""

from __future__ import annotations

import os
import json
from dataclasses import dataclass
from pathlib import Path

try:
    from .state.layout import ClientLayout
except ImportError:  # Direct execution from distribution/client during migration.
    from state.layout import ClientLayout


HAND_ALIASES = {
    "cc": "claude-code",
    "claude": "claude-code",
    "claude-code": "claude-code",
    "codex": "codex",
    "hermes": "hermes",
}


class ClientConnectionError(RuntimeError):
    pass


def canonical_hand(value: str) -> str:
    try:
        return HAND_ALIASES[str(value or "").strip().lower()]
    except KeyError as error:
        raise ClientConnectionError(f"unknown OC Hand: {value!r}") from error


def _private_value(path: Path) -> str:
    try:
        if path.stat().st_mode & 0o077:
            raise ClientConnectionError(f"OC Client private state has unsafe permissions: {path.name}")
        value = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError as error:
        raise ClientConnectionError(f"OC Client state is unavailable: {path.name}") from error
    except OSError as error:
        raise ClientConnectionError(f"OC Client state cannot be read: {path.name}") from error
    if not value:
        raise ClientConnectionError(f"OC Client state is empty: {path.name}")
    return value


@dataclass(frozen=True, slots=True)
class ConnectionRegistry:
    layout: ClientLayout

    @classmethod
    def resolve(cls, root: str | Path | None = None) -> "ConnectionRegistry":
        return cls(ClientLayout.resolve(root))

    def endpoint(self, surface: str = "runtime") -> str:
        if surface not in {"runtime", "architecture"}:
            raise ClientConnectionError(f"unknown OC surface: {surface!r}")
        if surface == "architecture":
            value = os.environ.get("OC_ARCHITECTURE_BASE_URL") or _private_value(
                self.layout.root / "architecture-base-url"
            )
        else:
            value = os.environ.get("OC_APP_BASE_URL") or _private_value(
                self.layout.root / "app-base-url"
            )
        if not value.startswith(("http://", "https://")):
            raise ClientConnectionError(
                f"OC Client {surface} base URL is not an absolute HTTP(S) URL"
            )
        return value.rstrip("/")

    def credential_path(self, subject: str, *, surface: str = "runtime") -> Path:
        name = str(subject or "").strip().lower()
        if surface == "architecture":
            if name not in HAND_ALIASES:
                raise ClientConnectionError(
                    "Architecture credentials are addressed by Hand name"
                )
            return self.layout.root / "credentials" / "architecture" / canonical_hand(name)
        if surface != "runtime":
            raise ClientConnectionError(f"unknown OC surface: {surface!r}")
        if name in HAND_ALIASES:
            return self.layout.root / "credentials" / "hands" / canonical_hand(name)
        if name == "activity":
            return self.layout.root / "credentials" / "activity"
        if name.startswith("runner/"):
            runner = name.partition("/")[2]
            if not runner or "/" in runner or runner in {".", ".."}:
                raise ClientConnectionError("invalid Runner credential subject")
            return self.layout.root / "credentials" / "runners" / runner
        if name == "runner":
            return self.layout.root / "credentials" / "runner-token"
        if name == "client-device":
            return self.layout.root / "credentials" / "client-device"
        raise ClientConnectionError(f"unknown OC credential subject: {subject!r}")

    def token(self, subject: str, *, allow_legacy: bool = True,
              allow_environment: bool = True, surface: str = "runtime") -> str:
        variable = "OC_ARCHITECTURE_TOKEN" if surface == "architecture" else "OC_TOKEN"
        supplied = os.environ.get(variable) if allow_environment else None
        if supplied:
            return supplied.strip()
        selected = self.credential_path(subject, surface=surface)
        try:
            return _private_value(selected)
        except ClientConnectionError:
            if not allow_legacy or surface == "architecture":
                raise
        legacy = self._legacy_path(subject)
        return _private_value(legacy)

    def default_hand(self) -> str:
        supplied = os.environ.get("OC_HAND", "").strip()
        if supplied:
            return canonical_hand(supplied)
        if os.environ.get("CLAUDE_CODE_ENTRYPOINT") or os.environ.get("CLAUDECODE"):
            return "claude-code"
        if os.environ.get("CODEX_HOME"):
            return "codex"
        try:
            targets = json.loads((self.layout.root / "targets.json").read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            targets = []
        hands = [canonical_hand(item) for item in targets if item in HAND_ALIASES]
        if len(hands) == 1:
            return hands[0]
        raise ClientConnectionError("OC Hand is ambiguous; supply --hand or OC_HAND")

    def _legacy_path(self, subject: str) -> Path:
        name = str(subject or "").strip().lower()
        credentials = self.layout.root / "credentials"
        if name in HAND_ALIASES:
            hand = canonical_hand(name)
            old = "cc-token" if hand == "claude-code" else f"{hand}-token"
            path = credentials / old
            if path.exists():
                return path
        if name == "runner" and (credentials / "runner-token").exists():
            return credentials / "runner-token"
        return credentials / "access-token"


__all__ = [
    "ClientConnectionError",
    "ConnectionRegistry",
    "HAND_ALIASES",
    "canonical_hand",
]
