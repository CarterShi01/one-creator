#!/usr/bin/env python3
"""Validate and atomically publish the Team suggestions projection."""

from __future__ import annotations

import json
import sys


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


def write(document, *, store=None):
    if store is None:
        raise RuntimeError('explicit SQL suggestions store required')
    return store.write('team', validate(document))


def main(argv=None, *, store=None):
    if argv:
        raise ValueError("team-suggestions accepts its document on stdin")
    try:
        target = write(json.load(sys.stdin), store=store)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print("ERROR: %s" % exc, file=sys.stderr)
        return 1
    print(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
