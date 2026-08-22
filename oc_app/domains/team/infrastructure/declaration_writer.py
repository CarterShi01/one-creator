"""Transactional, comment-preserving Team declaration writer.

Role and Resource remain separate YAML authorities.  This adapter intentionally
edits only one list item, then validates the complete resulting document before
the write is allowed to remain visible.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import json
import subprocess
import sys

import jsonschema
import yaml

from domain.atomic_file import file_lock, write_text
from domain.store import upsert_entry


_REPO = Path(__file__).resolve().parents[4]


class TeamDeclarationError(ValueError):
    pass


class TeamDeclarationWriter:
    """Write one Role or Resource and roll back on any validation failure.

    ``post_validate`` is the host seam for Team's existing cross-file validator;
    it receives no caller data and must raise on failure.  It is deliberately
    outside the per-file schema check because roster validation also owns Hands,
    role bodies, selector references, and generated profile parity.
    """

    def __init__(self, roster_path: Path | None = None, catalog_path: Path | None = None,
                 *, post_validate: Callable[[], None] | None = None,
                 refresh: Callable[[], None] | None = None) -> None:
        self.roster_path = roster_path or _REPO / "team" / "core" / "roster.yaml"
        self.catalog_path = catalog_path or _REPO / "team" / "core" / "catalog.yaml"
        production_paths = self.roster_path == _REPO / "team" / "core" / "roster.yaml" and self.catalog_path == _REPO / "team" / "core" / "catalog.yaml"
        self._post_validate = post_validate or (self._production_validate if production_paths else None)
        self._refresh = refresh or (self._production_refresh if production_paths else None)

    def upsert_role(self, name: str, *, labels: dict | None = None, model: str | None = None,
                    description: str | None = None, bind: list | None = None,
                    metadata: dict | None = None) -> dict:
        return self._upsert(
            self.roster_path, "roles", name,
            {"labels": labels, "model": model, "description": description, "bind": bind, "metadata": metadata},
            _REPO / "team" / "core" / "roster.schema.json", kind="role",
        )

    def upsert_resource(self, name: str, *, labels: dict | None = None,
                        description: str | None = None, license: str | None = None,
                        mcp: dict | None = None, metadata: dict | None = None) -> dict:
        return self._upsert(
            self.catalog_path, "resources", name,
            {"labels": labels, "description": description, "license": license, "mcp": mcp, "metadata": metadata},
            _REPO / "team" / "core" / "catalog.schema.json", kind="resource",
        )

    def _upsert(self, path: Path, list_key: str, name: str, changes: dict[str, Any], schema_path: Path, *, kind: str) -> dict:
        if not isinstance(name, str) or not name:
            raise TeamDeclarationError("Team declaration name is required")
        with file_lock(str(path) + ".lock"):
            original = path.read_text(encoding="utf-8")
            document = self._document(original, path)
            rows = document.get(list_key) or []
            old = next((dict(row) for row in rows if isinstance(row, dict) and row.get("name") == name), None)
            entry = dict(old or {})
            entry.update({key: value for key, value in changes.items() if value is not None})
            if not entry.get("description"):
                raise TeamDeclarationError("Team declaration description is required")
            self._hard_axes(entry, kind)
            replacement, created = upsert_entry(original, list_key, name, entry, "name")
            try:
                candidate = self._document(replacement, path)
                self._schema_validate(candidate, schema_path)
                write_text(str(path), replacement)
                if self._post_validate:
                    self._post_validate()
                if self._refresh:
                    self._refresh()
            except Exception:
                # A validator or renderer can fail after the atomic candidate
                # write.  Restore the exact original bytes before propagating.
                if path.read_text(encoding="utf-8") != original:
                    write_text(str(path), original)
                raise
        return {"ok": True, "file": str(path), "name": name, "created": created}

    @staticmethod
    def _document(text: str, path: Path) -> dict[str, Any]:
        try:
            document = yaml.safe_load(text) or {}
        except yaml.YAMLError as error:
            raise TeamDeclarationError(f"Team declaration cannot parse: {path}") from error
        if not isinstance(document, dict):
            raise TeamDeclarationError(f"Team declaration must be a mapping: {path}")
        return document

    @staticmethod
    def _hard_axes(entry: dict[str, Any], kind: str) -> None:
        labels = entry.get("labels")
        if not isinstance(labels, dict):
            raise TeamDeclarationError("Team declaration labels are required")
        if kind == "role" and not labels.get("hand"):
            raise TeamDeclarationError("Team Role labels.hand is required")
        if kind == "resource" and not labels.get("kind"):
            raise TeamDeclarationError("Team Resource labels.kind is required")

    @staticmethod
    def _schema_validate(document: dict[str, Any], schema_path: Path) -> None:
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        try:
            jsonschema.validators.validator_for(schema)(schema).validate(document)
        except jsonschema.ValidationError as error:
            raise TeamDeclarationError(error.message) from error

    @staticmethod
    def _production_validate() -> None:
        subprocess.run([sys.executable, str(_REPO / "team" / "team-ops" / "validate.py")],
                       cwd=_REPO, check=True, capture_output=True, text=True)

    @staticmethod
    def _production_refresh() -> None:
        subprocess.run([sys.executable, str(_REPO / "team" / "views" / "gen_roster.py")],
                       cwd=_REPO, check=True, capture_output=True, text=True)
