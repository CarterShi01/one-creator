"""Read-only public API over a compiled Distribution profile release."""
from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DEFAULT_RELEASE = ROOT.parent / ".gen" / "profiles"


def catalog(release: Path | str = DEFAULT_RELEASE) -> dict[str, object]:
    return json.loads((Path(release) / "catalog.json").read_text(encoding="utf-8"))


def profiles(release: Path | str = DEFAULT_RELEASE) -> list[dict[str, object]]:
    return list(catalog(release).get("profiles") or ())


def profile(ref: str, release: Path | str = DEFAULT_RELEASE) -> dict[str, object]:
    for item in profiles(release):
        if item.get("ref") == ref:
            return item
    raise KeyError(ref)


def content(ref: str, release: Path | str = DEFAULT_RELEASE) -> bytes:
    root = Path(release)
    document = catalog(root)
    record = next((item for item in document.get("contents") or () if item.get("ref") == ref), None)
    if record is None:
        raise KeyError(ref)
    return (root / "content" / "sha256" / str(record["digest"]).split(":", 1)[1]).read_bytes()


__all__ = ["catalog", "content", "profile", "profiles"]
