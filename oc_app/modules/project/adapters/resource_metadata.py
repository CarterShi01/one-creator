"""Small Project metadata index on the same locked Content Store."""

from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ..domain.resource_metadata import ResourceMetadata
from .resource_layout import LEGACY_GENRES, METADATA_PATH


class MetadataIndex(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: str = Field(default="oc.project-resources/1", alias="schema",
                                pattern=r"^oc\.project-resources/1$")
    records: dict[str, ResourceMetadata] = Field(default_factory=dict)


def encode(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


class ProjectResourceMetadata:
    def __init__(self, files: Any, *, max_bytes: int) -> None:
        self.files, self.max_bytes = files, max_bytes

    def load(self) -> tuple[MetadataIndex, str | None]:
        try:
            row = self.files.read(METADATA_PATH, byte_budget=self.max_bytes)
        except FileNotFoundError:
            return MetadataIndex(), None
        if row["truncated"]:
            raise ValueError("Project resource metadata index exceeds the provider limit")
        return MetadataIndex.model_validate_json(bytes(row["data"])), row["etag"]

    @staticmethod
    def body(index: MetadataIndex) -> bytes:
        return encode(index.model_dump(mode="json", by_alias=True))

    @staticmethod
    def default(path: str) -> ResourceMetadata:
        head = path.partition("/")[0]
        return ResourceMetadata(doc_type=head if head in LEGACY_GENRES else None)

    def get(self, index: MetadataIndex, path: str) -> ResourceMetadata:
        return index.records.get(path, self.default(path)).model_copy(deep=True)

    def save(self, index: MetadataIndex, *, expected_etag: str | None) -> dict:
        data = self.body(index)
        if len(data) > self.max_bytes:
            raise ValueError("Project resource metadata index exceeds the provider limit")
        return self.files.write(METADATA_PATH, data, expected_etag=expected_etag,
                                create_only=expected_etag is None)


__all__ = ["MetadataIndex", "ProjectResourceMetadata", "encode"]
