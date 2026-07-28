#!/usr/bin/env python3
"""Optional build-time oracle using the pinned official Python SDK."""

import json
import os

from google.protobuf.json_format import ParseDict
from google.protobuf.descriptor import FieldDescriptor
from google.api import field_behavior_pb2
from a2a.types import a2a_pb2


HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURES = os.path.join(HERE, "fixtures")
MATERIALIZE_DIR = os.path.dirname(HERE)
TASK_DIR = os.path.dirname(MATERIALIZE_DIR)


def _load(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as stream:
        return json.load(stream)


def _field_type(field):
    scalar_types = {
        FieldDescriptor.TYPE_BOOL: "bool",
        FieldDescriptor.TYPE_BYTES: "bytes",
        FieldDescriptor.TYPE_INT32: "int32",
        FieldDescriptor.TYPE_STRING: "string",
    }
    if field.type in scalar_types:
        return scalar_types[field.type]
    if field.type == FieldDescriptor.TYPE_MESSAGE:
        full_name = field.message_type.full_name
        return full_name if full_name.startswith("google.protobuf.") else field.message_type.name
    if field.type == FieldDescriptor.TYPE_ENUM:
        return field.enum_type.name
    raise AssertionError("unhandled official field type %s for %s" % (field.type, field.full_name))


def _cardinality(field):
    if field.is_repeated:
        return "repeated"
    if field.containing_oneof and field.containing_oneof.name == "_%s" % field.name:
        return "optional"
    return "singular"


def _descriptor_field(field):
    behaviors = field.GetOptions().Extensions[field_behavior_pb2.field_behavior]
    return {
        "protoName": field.name,
        "jsonName": field.json_name,
        "number": field.number,
        "type": _field_type(field),
        "cardinality": _cardinality(field),
        "required": field_behavior_pb2.REQUIRED in behaviors,
    }


ParseDict(_load("send-message-request.v1.json"), a2a_pb2.SendMessageRequest())
ParseDict(_load("task.v1.json"), a2a_pb2.Task())

artifact_path = os.path.join(TASK_DIR, ".gen", "task-protocol.v1.json")
with open(artifact_path, encoding="utf-8") as stream:
    artifact = json.load(stream)

for message_name, generated in artifact["messages"].items():
    official = a2a_pb2.DESCRIPTOR.message_types_by_name[message_name]
    actual_fields = [_descriptor_field(field) for field in official.fields]
    assert generated["fields"] == actual_fields, "%s descriptor drift" % message_name

for enum_name, generated in artifact["enums"].items():
    official = a2a_pb2.DESCRIPTOR.enum_types_by_name[enum_name]
    actual_values = [{"name": value.name, "number": value.number} for value in official.values]
    assert generated == actual_values, "%s enum drift" % enum_name

print("PASS official a2a-sdk ProtoJSON fixtures and descriptors")
