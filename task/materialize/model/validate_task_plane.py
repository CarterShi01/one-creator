#!/usr/bin/env python3
"""Validate the Task Plane protocol pin before any runtime consumes it."""

import json
import os
import re
import sys

import yaml


HERE = os.path.dirname(os.path.abspath(__file__))
TASK_DIR = os.path.dirname(os.path.dirname(HERE))
REPO_DIR = os.path.dirname(TASK_DIR)
if REPO_DIR not in sys.path:
    sys.path.insert(0, REPO_DIR)

from task.materialize.model.a2a_contract import (  # noqa: E402
    load_protocol_artifact,
    validate_protocol_artifact,
)
from task.materialize.model.extension import load_extension_schema  # noqa: E402

CORE_DIR = os.path.join(TASK_DIR, "core")
CONFIG_PATH = os.path.join(CORE_DIR, "task-plane.yaml")
SCHEMA_PATH = os.path.join(CORE_DIR, "task-plane.schema.json")


def _load():
    with open(CONFIG_PATH, encoding="utf-8") as stream:
        config = yaml.safe_load(stream) or {}
    with open(SCHEMA_PATH, encoding="utf-8") as stream:
        schema = json.load(stream)
    return config, schema


def check():
    errors = []
    warnings = []
    config, schema = _load()

    try:
        import jsonschema

        validator = jsonschema.Draft202012Validator(schema)
        for error in sorted(validator.iter_errors(config), key=lambda item: list(item.path)):
            path = ".".join(str(part) for part in error.path) or "<root>"
            errors.append("schema %s: %s" % (path, error.message))
    except ImportError:
        warnings.append("jsonschema is unavailable; strict schema validation was skipped")

    a2a = config.get("a2a") or {}
    release = a2a.get("release", "")
    proto_url = a2a.get("normative_proto", "")
    if release and ("/%s/" % release) not in proto_url:
        errors.append("normative_proto does not use the pinned release")
    if not re.fullmatch(r"[0-9a-f]{64}", str(a2a.get("sha256", ""))):
        errors.append("a2a.sha256 must be a lowercase SHA-256 digest")

    sdk = a2a.get("sdk") or {}
    if sdk.get("runtime_adopted") is not False:
        errors.append("the Python >=3.10 SDK must not become a Brain runtime dependency")

    defaults = config.get("runtime_defaults") or {}
    heartbeat = defaults.get("attempt_heartbeat_sec", 0)
    lease_ttl = defaults.get("attempt_lease_ttl_sec", 0)
    if isinstance(heartbeat, int) and isinstance(lease_ttl, int) and heartbeat >= lease_ttl:
        errors.append("attempt heartbeat must be shorter than the lease TTL")

    try:
        protocol_artifact = load_protocol_artifact()
        errors.extend(validate_protocol_artifact(protocol_artifact))
    except Exception as error:
        errors.append("generated protocol artifact: %s" % error)

    try:
        extension_schema = load_extension_schema()
        expected_defs = {
            "sendMessageRequestMetadata",
            "taskMetadata",
            "statusMessageMetadata",
        }
        missing_defs = expected_defs - set(extension_schema.get("$defs", {}))
        if missing_defs:
            errors.append("extension schema lacks definitions: %s" % sorted(missing_defs))
        try:
            import jsonschema

            jsonschema.Draft202012Validator.check_schema(extension_schema)
        except ImportError:
            warnings.append("jsonschema is unavailable; extension meta-schema check was skipped")
    except Exception as error:
        errors.append("extension schema: %s" % error)

    return errors, warnings


def main():
    errors, warnings = check()
    for warning in warnings:
        print("WARN %s" % warning)
    for error in errors:
        print("ERROR %s" % error)
    if errors:
        return 1
    print("PASS task-plane core pin")
    return 0


if __name__ == "__main__":
    sys.exit(main())
