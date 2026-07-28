"""Pinned A2A contract loading and proto-derived wire validation."""

import hashlib
import base64
import binascii
import datetime
import json
import os
import re
import urllib.request

import yaml


HERE = os.path.dirname(os.path.abspath(__file__))
MATERIALIZE_DIR = os.path.dirname(HERE)
TASK_DIR = os.path.dirname(MATERIALIZE_DIR)
REPO_DIR = os.path.dirname(TASK_DIR)
CORE_DIR = os.path.join(TASK_DIR, "core")
GEN_DIR = os.path.join(TASK_DIR, ".gen")
CONFIG_PATH = os.path.join(CORE_DIR, "task-plane.yaml")
PROTOCOL_ARTIFACT_PATH = os.path.join(GEN_DIR, "task-protocol.v1.json")

_ROOT_MESSAGE_NAMES = (
    "Task",
    "TaskStatus",
    "Part",
    "Message",
    "Artifact",
    "SendMessageConfiguration",
    "SendMessageRequest",
    "GetTaskRequest",
    "ListTasksRequest",
    "ListTasksResponse",
    "CancelTaskRequest",
)
_SCALAR_TYPES = {"bool", "bytes", "int32", "string"}
_WELL_KNOWN_TYPES = {
    "google.protobuf.Struct",
    "google.protobuf.Timestamp",
    "google.protobuf.Value",
}


class ContractError(ValueError):
    pass


def load_contract(path=None):
    with open(path or CONFIG_PATH, encoding="utf-8") as stream:
        return yaml.safe_load(stream) or {}


def load_protocol_artifact(path=None):
    with open(path or PROTOCOL_ARTIFACT_PATH, encoding="utf-8") as stream:
        return json.load(stream)


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def read_pinned_proto(path=None, allow_network=False):
    config = load_contract()
    expected = config["a2a"]["sha256"]
    if path:
        with open(path, "rb") as stream:
            data = stream.read()
    elif allow_network:
        with urllib.request.urlopen(config["a2a"]["normative_proto"], timeout=30) as response:
            data = response.read()
    else:
        raise ContractError("a proto path is required unless allow_network=True")
    actual = _sha256(data)
    if actual != expected:
        raise ContractError("normative proto hash mismatch: expected %s, got %s" % (expected, actual))
    return data


def _without_line_comments(text):
    return "\n".join(line.split("//", 1)[0] for line in text.splitlines())


def _block(text, kind, name):
    match = re.search(r"\b%s\s+%s\s*\{" % (kind, re.escape(name)), text)
    if not match:
        raise ContractError("%s %s is absent from the normative proto" % (kind, name))
    start = match.end()
    depth = 1
    index = start
    while index < len(text) and depth:
        if text[index] == "{":
            depth += 1
        elif text[index] == "}":
            depth -= 1
        index += 1
    if depth:
        raise ContractError("unclosed %s %s block" % (kind, name))
    return text[start:index - 1]


def _json_name(proto_name):
    pieces = proto_name.split("_")
    return pieces[0] + "".join(piece[:1].upper() + piece[1:] for piece in pieces[1:])


def _message_descriptor(proto_text, name):
    body = _without_line_comments(_block(proto_text, "message", name))
    fields = []
    for statement in body.split(";"):
        match = re.search(
            r"(?:(optional|repeated)\s+)?([.A-Za-z0-9_]+)\s+([A-Za-z0-9_]+)\s*=\s*([0-9]+)\s*(?:\[(.*)\])?\s*$",
            statement.strip(),
            re.DOTALL,
        )
        if not match:
            continue
        cardinality, field_type, proto_name, number, annotations = match.groups()
        fields.append({
            "protoName": proto_name,
            "jsonName": _json_name(proto_name),
            "number": int(number),
            "type": field_type,
            "cardinality": cardinality or "singular",
            "required": "field_behavior) = REQUIRED" in (annotations or ""),
        })
    fields.sort(key=lambda field: field["number"])
    if not fields:
        raise ContractError("no fields parsed for message %s" % name)
    return {
        "fields": fields,
        "requiredJsonFields": [field["jsonName"] for field in fields if field["required"]],
    }


def _enum_descriptor(proto_text, name):
    body = _without_line_comments(_block(proto_text, "enum", name))
    values = []
    for symbol, number in re.findall(r"\b([A-Z][A-Z0-9_]*)\s*=\s*([0-9]+)\s*;", body):
        values.append({"name": symbol, "number": int(number)})
    if not values:
        raise ContractError("no values parsed for enum %s" % name)
    return values


def build_protocol_artifact(proto_bytes):
    config = load_contract()
    expected = config["a2a"]["sha256"]
    actual = _sha256(proto_bytes)
    if actual != expected:
        raise ContractError("normative proto hash mismatch: expected %s, got %s" % (expected, actual))
    text = proto_bytes.decode("utf-8")
    clean_text = _without_line_comments(text)
    declared_messages = set(re.findall(r"^message\s+([A-Za-z0-9_]+)\s*\{", clean_text, re.MULTILINE))
    declared_enums = set(re.findall(r"^enum\s+([A-Za-z0-9_]+)\s*\{", clean_text, re.MULTILINE))
    messages = {}
    enums = {}
    pending = list(_ROOT_MESSAGE_NAMES)
    while pending:
        name = pending.pop(0)
        if name in messages:
            continue
        if name not in declared_messages:
            raise ContractError("referenced message %s is not declared by the normative proto" % name)
        descriptor = _message_descriptor(text, name)
        messages[name] = descriptor
        for field in descriptor["fields"]:
            field_type = field["type"]
            if field_type in declared_messages:
                if field_type not in messages:
                    pending.append(field_type)
            elif field_type in declared_enums:
                if field_type not in enums:
                    enums[field_type] = _enum_descriptor(text, field_type)
            elif field_type not in _SCALAR_TYPES and field_type not in _WELL_KNOWN_TYPES:
                raise ContractError("unsupported transitive proto type %s" % field_type)
    contract = {
        "schemaVersion": 1,
        "protocolVersion": config["a2a"]["protocol_version"],
        "source": {
            "release": config["a2a"]["release"],
            "commit": config["a2a"]["release_commit"],
            "url": config["a2a"]["normative_proto"],
            "sha256": actual,
        },
        "wire": {
            "fieldCase": "camelCase",
            "enumCase": "SCREAMING_SNAKE_CASE",
        },
        "messages": dict(sorted(messages.items())),
        "enums": dict(sorted(enums.items())),
    }
    contract["contractSha256"] = _artifact_digest(contract)
    return contract


def _artifact_digest(artifact):
    content = dict(artifact)
    content.pop("contractSha256", None)
    encoded = json.dumps(content, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return _sha256(encoded)


def _enum_names(artifact, name):
    return {item["name"] for item in artifact["enums"][name]}


def _is_json_value(value):
    try:
        json.dumps(value, allow_nan=False)
        return True
    except (TypeError, ValueError):
        return False


def _validate_scalar(field_type, value, path, errors):
    if field_type == "string":
        if not isinstance(value, str):
            errors.append("%s must be a string" % path)
    elif field_type == "bool":
        if type(value) is not bool:
            errors.append("%s must be a boolean" % path)
    elif field_type == "int32":
        integer = value
        if isinstance(value, str) and re.fullmatch(r"-?(?:0|[1-9][0-9]*)", value):
            integer = int(value)
        if type(integer) is not int or not -(2 ** 31) <= integer < 2 ** 31:
            errors.append("%s must be a signed 32-bit integer" % path)
    elif field_type == "bytes":
        if not isinstance(value, str):
            errors.append("%s must be a base64 string" % path)
        else:
            try:
                base64.b64decode(value, validate=True)
            except (binascii.Error, ValueError):
                errors.append("%s must be valid base64" % path)
    elif field_type == "google.protobuf.Struct":
        if not isinstance(value, dict) or not _is_json_value(value):
            errors.append("%s must be a JSON object" % path)
    elif field_type == "google.protobuf.Value":
        if not _is_json_value(value):
            errors.append("%s must be a JSON value" % path)
    elif field_type == "google.protobuf.Timestamp":
        if not isinstance(value, str) or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,9})?Z",
            value or "",
        ):
            errors.append("%s must be an RFC 3339 UTC timestamp" % path)
        else:
            try:
                datetime.datetime.fromisoformat(value[:-1] + "+00:00")
            except ValueError:
                errors.append("%s must be a valid RFC 3339 UTC timestamp" % path)
    else:
        errors.append("%s uses unsupported proto type %s" % (path, field_type))


def _validate_message(name, document, artifact, path, errors):
    if not isinstance(document, dict):
        errors.append("%s must be an object" % path)
        return
    descriptor = artifact["messages"][name]
    fields = {field["jsonName"]: field for field in descriptor["fields"]}
    unknown = sorted(set(document) - set(fields))
    if unknown:
        errors.append("%s has unknown or non-ProtoJSON fields: %s" % (path, unknown))
    for required in descriptor["requiredJsonFields"]:
        if required not in document:
            errors.append("%s.%s is required" % (path, required))
    for json_name, field in fields.items():
        if field["protoName"] != json_name and field["protoName"] in document:
            errors.append("%s.%s must use ProtoJSON name %s" % (path, field["protoName"], json_name))
        if json_name not in document:
            continue
        value = document[json_name]
        values = value if field["cardinality"] == "repeated" and isinstance(value, list) else [value]
        if field["cardinality"] == "repeated" and not isinstance(value, list):
            errors.append("%s.%s must be an array" % (path, json_name))
            continue
        if field["type"] in artifact["messages"]:
            for index, item in enumerate(values):
                suffix = "[%d]" % index if field["cardinality"] == "repeated" else ""
                _validate_message(field["type"], item, artifact, "%s.%s%s" % (path, json_name, suffix), errors)
        elif field["type"] in artifact["enums"]:
            allowed = _enum_names(artifact, field["type"])
            for index, item in enumerate(values):
                suffix = "[%d]" % index if field["cardinality"] == "repeated" else ""
                if item not in allowed:
                    errors.append("%s.%s%s must be one of %s" % (path, json_name, suffix, sorted(allowed)))
        else:
            for index, item in enumerate(values):
                suffix = "[%d]" % index if field["cardinality"] == "repeated" else ""
                _validate_scalar(field["type"], item, "%s.%s%s" % (path, json_name, suffix), errors)
    if name in ("Message", "Artifact") and not document.get("parts"):
        errors.append("%s.parts must contain at least one Part" % path)
    if name == "Part":
        content = [key for key in ("text", "raw", "url", "data") if key in document]
        if len(content) != 1:
            errors.append("%s must contain exactly one of text/raw/url/data" % path)


def validate_core_document(message_name, document, artifact=None):
    artifact = artifact or load_protocol_artifact()
    if message_name not in artifact.get("messages", {}):
        raise ContractError("unsupported core message: %s" % message_name)
    errors = []
    _validate_message(message_name, document, artifact, message_name, errors)
    return errors


def validate_protocol_artifact(artifact=None):
    artifact = artifact or load_protocol_artifact()
    config = load_contract()
    errors = []
    if artifact.get("contractSha256") != _artifact_digest(artifact):
        errors.append("generated protocol contractSha256 is invalid")
    source = artifact.get("source") or {}
    for key, expected in (
        ("release", config["a2a"]["release"]),
        ("commit", config["a2a"]["release_commit"]),
        ("url", config["a2a"]["normative_proto"]),
        ("sha256", config["a2a"]["sha256"]),
    ):
        if source.get(key) != expected:
            errors.append("generated protocol source.%s does not match task-plane.yaml" % key)
    required_states = {
        "TASK_STATE_UNSPECIFIED",
        "TASK_STATE_SUBMITTED",
        "TASK_STATE_WORKING",
        "TASK_STATE_COMPLETED",
        "TASK_STATE_FAILED",
        "TASK_STATE_CANCELED",
        "TASK_STATE_INPUT_REQUIRED",
        "TASK_STATE_REJECTED",
        "TASK_STATE_AUTH_REQUIRED",
    }
    actual_states = _enum_names(artifact, "TaskState")
    if actual_states != required_states:
        errors.append("official TaskState set changed: %s" % sorted(actual_states))
    return errors
