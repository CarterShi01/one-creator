"""Accepted Artifact metadata projection with host-owned lookup and schema ports."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
import re
from typing import Any

import yaml


class ArtifactNotFound(LookupError):
    pass


_TOKEN = re.compile(r"^[a-z0-9][a-z0-9._-]*$")


class ArtifactResources:
    def __init__(self, *, find_workitem: Callable[[str], dict[str, Any]], authorize: Callable[[str], object],
                 resolve: Callable[[str], str | Path | None], valid_index: Callable[[dict[str, Any]], bool]) -> None:
        self._find_workitem, self._authorize, self._resolve, self._valid_index = find_workitem, authorize, resolve, valid_index

    def read(self, workitem: str, artifact: str) -> dict[str, Any]:
        workitem, artifact = str(workitem or ""), str(artifact or "")
        if not _TOKEN.fullmatch(workitem) or not _TOKEN.fullmatch(artifact):
            raise ArtifactNotFound(f"artifact://{workitem}/{artifact}")
        try:
            manifest = self._find_workitem(workitem)
            project_ref = str(manifest.get("project_ref") or "")
            project = project_ref.removeprefix("project://")
            if not project or project_ref != f"project://{project}":
                raise ArtifactNotFound(workitem)
            self._authorize(project)
            if manifest.get("status") != "accepted":
                raise ArtifactNotFound(workitem)
            index_ref = manifest.get("artifact_index_ref")
            if not isinstance(index_ref, str) or not index_ref.startswith(f"work://{project}/"):
                raise ArtifactNotFound(workitem)
            index_path = self._resolve(index_ref)
            if index_path is None:
                raise ArtifactNotFound(index_ref)
            document = yaml.safe_load(Path(index_path).read_text(encoding="utf-8")) or {}
            expected_ref = f"workitem://{project}/{workitem}"
            if not self._valid_index(document) or document.get("workitem_ref") != expected_ref:
                raise ArtifactNotFound(index_ref)
            item = next((row for row in document.get("artifacts") or () if row.get("artifact_id") == artifact), None)
            if item is None:
                raise ArtifactNotFound(artifact)
            return {"workitem_ref": expected_ref, "project_ref": project_ref, "artifact_id": item.get("artifact_id"),
                    "title": item.get("title"), "summary": item.get("summary"),
                    "producer_card_ref": item.get("producer_card_ref"), "producer_role_ref": item.get("producer_role_ref"),
                    "refs": list(item.get("refs") or ()), "verified_by_refs": list(item.get("verified_by_refs") or ())}
        except ArtifactNotFound:
            raise
        except (KeyError, LookupError, PermissionError, OSError, UnicodeError, ValueError, yaml.YAMLError) as error:
            raise ArtifactNotFound(f"artifact://{workitem}/{artifact}") from error


__all__ = ["ArtifactNotFound", "ArtifactResources"]
