"""Content-addressed release store for Profile instructions and skills."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass


@dataclass(frozen=True)
class ContentRecord:
    ref: str
    digest: str
    size: int
    media_type: str
    provenance: str

    def to_dict(self) -> dict[str, object]:
        return {"ref": self.ref, "digest": self.digest, "size": self.size,
                "media_type": self.media_type, "provenance": self.provenance}


class ContentStore:
    def __init__(self):
        self.records: dict[str, ContentRecord] = {}
        self.blobs: dict[str, bytes] = {}

    def add(self, ref: str, body: bytes, *, media_type: str = "text/markdown",
            provenance: str) -> ContentRecord:
        if ref in self.records:
            raise ValueError(f"duplicate content ref: {ref}")
        digest = "sha256:" + hashlib.sha256(body).hexdigest()
        record = ContentRecord(ref, digest, len(body), media_type, provenance)
        self.records[ref] = record
        self.blobs.setdefault(digest, body)
        return record


__all__ = ["ContentRecord", "ContentStore"]
