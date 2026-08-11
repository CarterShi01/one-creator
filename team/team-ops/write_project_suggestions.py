#!/usr/bin/env python3
"""Validate and atomically publish project-learner suggestions."""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path


TEAM = Path(__file__).resolve().parents[1]
if str(TEAM) not in sys.path:
    sys.path.insert(0, str(TEAM))
from materialize import api  # noqa: E402


TYPES = {"stalled", "focus", "debt", "attribution", "horizon", "other"}
PRIORITIES = {"high", "medium", "low"}
FIELDS = {"id", "type", "priority", "title", "reason", "evidence", "handoff"}


def validate(document):
    if not isinstance(document, list) or len(document) > 100:
        raise ValueError("suggestions must be a list of at most 100 items")
    seen = set()
    for index, item in enumerate(document):
        if not isinstance(item, dict) or set(item) != FIELDS:
            raise ValueError("suggestion %d has an invalid field set" % index)
        identity = str(item["id"] or "").strip()
        if not identity or identity in seen:
            raise ValueError("suggestion ids must be non-empty and unique")
        seen.add(identity)
        if item["type"] not in TYPES or item["priority"] not in PRIORITIES:
            raise ValueError("suggestion %s has an invalid type/priority" % identity)
        if not isinstance(item["evidence"], list) or len(item["evidence"]) > 30:
            raise ValueError("suggestion %s evidence must be a bounded list" % identity)
        if any(not isinstance(value, str) or not value.strip() for value in item["evidence"]):
            raise ValueError("suggestion %s evidence must contain non-empty strings" % identity)
        for field in ("title", "reason", "handoff"):
            if not str(item[field]).strip():
                raise ValueError("suggestion %s is missing %s" % (identity, field))
    return document


def write(project, document):
    target = Path(api.paths.project_suggestions(
        api.paths.resolve_hermes_home(os.fspath(TEAM)), project, ensure_dir=True))
    payload = (json.dumps(validate(document), ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    fd, temporary = tempfile.mkstemp(prefix=".project-suggestions-", dir=target.parent)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as stream:
            fd = -1
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    finally:
        if fd >= 0:
            os.close(fd)
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
    return target


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", required=True)
    args = parser.parse_args()
    try:
        target = write(args.project, json.load(sys.stdin))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print("ERROR: %s" % exc, file=sys.stderr)
        return 1
    print(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
