"""Build, write and compare an AgentProfileRelease file tree."""
from __future__ import annotations

import json
from pathlib import Path

from profile_catalog import compile_catalog, digest


def build(repo: Path) -> dict[str, bytes]:
    catalog, store = compile_catalog(repo)
    catalog_bytes = (json.dumps(catalog, ensure_ascii=False, indent=2,
                                sort_keys=True) + "\n").encode()
    manifest_body = {
        "schema": "oc.release/1",
        "kind": "agent-profile",
        "version": catalog["content_digest"],
        "source_revision": catalog["source_revision"],
        "catalog": {"path": "catalog.json", "digest": digest(catalog)},
        "compatibility": {"min_reader": 1, "max_reader": 1},
        "blobs": [{"digest": key, "path": f"content/sha256/{key.split(':', 1)[1]}"}
                  for key in sorted(store.blobs)],
    }
    manifest = {**manifest_body, "content_digest": digest(manifest_body)}
    files = {
        "catalog.json": catalog_bytes,
        "manifest.json": (json.dumps(manifest, ensure_ascii=False, indent=2,
                                     sort_keys=True) + "\n").encode(),
    }
    for key, body in store.blobs.items():
        files[f"content/sha256/{key.split(':', 1)[1]}"] = body
    return files


def write(files: dict[str, bytes], root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
    expected = set(files)
    for path in sorted(root.rglob("*"), reverse=True):
        if path.is_file() and path.relative_to(root).as_posix() not in expected:
            path.unlink()
        elif path.is_dir() and not any(path.iterdir()):
            path.rmdir()
    for relative, body in files.items():
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body)


def drift(files: dict[str, bytes], root: Path) -> list[str]:
    actual = {path.relative_to(root).as_posix(): path.read_bytes()
              for path in root.rglob("*") if path.is_file()} if root.is_dir() else {}
    return sorted({*files, *actual} - {path for path in files
                                      if path in actual and files[path] == actual[path]})


__all__ = ["build", "drift", "write"]
