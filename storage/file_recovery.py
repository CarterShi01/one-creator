"""Read-only recovery plan for FileDurabilityError and interrupted native moves.

Never publish temps, restore, unlink, GC or create locks. A plan is NOT an
authorization to clean. Freeze writers / take an approved snapshot first.
"""
import json
from pathlib import Path

from .adapters.filesystem import DirectoryBoundary, normalize_relative_path
from .context_cutover import inventory, digest
from .files import open_file_at


def plan(root):
    root = Path(root)
    snapshot = inventory(root, internal=True)
    entries = snapshot["entries"]
    findings = []
    for path, facts in entries.items():
        if Path(path).name.startswith(".oc-storage-tmp-"):
            findings.append({"path": path, "kind": "unpublished-temp", "sha256": facts["sha256"]})
        if "staging" in Path(path).parts and facts["kind"] == "file":
            findings.append({"path": path, "kind": "staging-needs-owner-reference-check",
                             "sha256": facts["sha256"]})
        if path.startswith(".oc-storage/trash/") and path.endswith("/meta.json"):
            with DirectoryBoundary(root).open_parent(path) as (fd, name):
                with open_file_at(fd, name) as stream:
                    raw = stream.read(65537)
            try:
                if len(raw) > 65536:
                    raise ValueError("oversized metadata")
                meta = json.loads(raw)
                original = normalize_relative_path(meta["original_path"])
                payload = path.removesuffix("meta.json") + "payload"
                body, prior = entries.get(payload), entries.get(original)
                kind = ("trash-restorable" if body and not prior else
                        "trash-and-original-conflict" if body else
                        "meta-only-original-present" if prior else "meta-only-missing-body")
                expected = meta.get("etag")
                if body and body["kind"] == "file" and expected != "sha256:" + body["sha256"]:
                    kind = "trash-payload-hash-conflict"
                findings.append({"path": path, "kind": kind, "original_path": original,
                                 "expected_etag": expected})
            except (ValueError, KeyError, TypeError):
                findings.append({"path": path, "kind": "invalid-trash-metadata"})
        if path.startswith(".oc-storage/trash/") and path.endswith("/payload"):
            if path.removesuffix("payload") + "meta.json" not in entries:
                findings.append({"path": path, "kind": "orphan-trash-payload"})
    aliases = {}
    for path, row in entries.items():
        if row["kind"] == "file":
            aliases.setdefault(tuple(row["identity"]), []).append(path)
    findings.extend({"paths": paths, "kind": "move-double-name-needs-review"}
                    for paths in aliases.values() if len(paths) > 1)
    # Recheck after reading metadata: no claimed coherent view across drift.
    if inventory(root, internal=True) != snapshot:
        raise ValueError("recovery source drift; freeze writers and re-plan")
    return {"version": "oc.file-recovery/1", "root": str(root),
            "snapshot_digest": digest(snapshot), "findings": findings,
            "cleanup": "unsupported-without-separate-approved-owner-recovery",
            "automatic_gc": False}