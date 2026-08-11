#!/usr/bin/env python3
"""Validate and atomically publish the team-builder suggestions projection."""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path


TEAM = Path(__file__).resolve().parents[1]
if str(TEAM) not in sys.path:
    sys.path.insert(0, str(TEAM))
from materialize import api  # noqa: E402


TYPES = {"merge", "disable", "sharpen", "scope", "describe", "add"}
PRIORITIES = {"high", "medium", "low"}
FIELDS = {"id", "type", "priority", "title", "targets", "reason", "handoff"}


def validate(document):
    if not isinstance(document, list) or len(document) > 100:
        raise ValueError("suggestions must be a list of at most 100 items")
    seen = set()
    for index, item in enumerate(document):
        if not isinstance(item, dict) or set(item) != FIELDS:
            raise ValueError("suggestion %d has an invalid field set" % index)
        if not str(item["id"]).strip() or item["id"] in seen:
            raise ValueError("suggestion ids must be non-empty and unique")
        seen.add(item["id"])
        if item["type"] not in TYPES or item["priority"] not in PRIORITIES:
            raise ValueError("suggestion %s has an invalid type/priority" % item["id"])
        if not isinstance(item["targets"], list) or len(item["targets"]) > 30:
            raise ValueError("suggestion %s targets must be a bounded list" % item["id"])
        for field in ("title", "reason", "handoff"):
            if not str(item[field]).strip():
                raise ValueError("suggestion %s is missing %s" % (item["id"], field))
    return document


def write(document):
    target = Path(api.paths.oc_ledger(
        api.paths.resolve_hermes_home(os.fspath(TEAM)), ".oc-suggestions.json",
        ensure_dir=True))
    payload = (json.dumps(validate(document), ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    fd, temporary = tempfile.mkstemp(prefix=".oc-suggestions-", dir=target.parent)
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
    try:
        target = write(json.load(sys.stdin))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print("ERROR: %s" % exc, file=sys.stderr)
        return 1
    print(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
