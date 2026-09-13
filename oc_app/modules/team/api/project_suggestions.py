"""Stable Project-suggestion document contract owned by Team's state plane."""

from __future__ import annotations


TYPES = {"stalled", "focus", "debt", "attribution", "horizon", "other"}
PRIORITIES = {"high", "medium", "low"}
FIELDS = {"id", "type", "priority", "title", "reason", "evidence", "handoff"}


def project_suggestion_scope(project: object) -> str:
    slug = str(project or "").strip().removeprefix("project://")
    if not slug or "/" in slug or ".." in slug:
        raise ValueError("invalid project slug")
    return "project:" + slug


def validate_project_suggestions(document):
    if not isinstance(document, list) or len(document) > 100: raise ValueError("suggestions must be a list of at most 100 items")
    seen = set()
    for index, item in enumerate(document):
        if not isinstance(item, dict) or set(item) != FIELDS: raise ValueError("suggestion %d has an invalid field set" % index)
        identity = str(item["id"] or "").strip()
        if not identity or identity in seen: raise ValueError("suggestion ids must be non-empty and unique")
        seen.add(identity)
        if item["type"] not in TYPES or item["priority"] not in PRIORITIES: raise ValueError("suggestion %s has an invalid type/priority" % identity)
        if not isinstance(item["evidence"], list) or len(item["evidence"]) > 30 or any(not isinstance(value, str) or not value.strip() for value in item["evidence"]): raise ValueError("suggestion %s evidence must be a bounded non-empty string list" % identity)
        if any(not str(item[field]).strip() for field in ("title", "reason", "handoff")): raise ValueError("suggestion %s is missing required text" % identity)
    return document


__all__ = ["project_suggestion_scope", "validate_project_suggestions"]
