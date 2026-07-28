#!/usr/bin/env python3
"""Offline P1 contract and extension regression gate."""

import copy
import json
import os
import sys
import unittest

import yaml


HERE = os.path.dirname(os.path.abspath(__file__))
MATERIALIZE_DIR = os.path.dirname(HERE)
TASK_DIR = os.path.dirname(MATERIALIZE_DIR)
REPO_DIR = os.path.dirname(TASK_DIR)
if REPO_DIR not in sys.path:
    sys.path.insert(0, REPO_DIR)

from task.materialize import api  # noqa: E402


FIXTURES = os.path.join(HERE, "fixtures")
URI = api.EXTENSION_URI


def _fixture(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as stream:
        return json.load(stream)


class TaskContractTest(unittest.TestCase):
    def test_public_api_and_pin(self):
        contract = api.load_contract()
        self.assertEqual(contract["a2a"]["release"], "v1.0.1")
        self.assertFalse(contract["a2a"]["sdk"]["runtime_adopted"])
        self.assertEqual(api.check()[0], 0)

    def test_official_protojson_fixtures(self):
        request = _fixture("send-message-request.v1.json")
        task = _fixture("task.v1.json")
        self.assertEqual(api.validate_core_document("SendMessageRequest", request), [])
        self.assertEqual(api.validate_task_document(task), [])
        self.assertEqual(
            set(api.validate_extension_placement("SendMessageRequest", request)),
            {"sendMessageRequestMetadata"},
        )
        self.assertEqual(
            set(api.validate_extension_placement("Task", task)),
            {"taskMetadata", "statusMessageMetadata"},
        )

    def test_core_rejects_shorthand_enum_and_snake_case(self):
        task = _fixture("task.v1.json")
        task["status"]["state"] = "SUBMITTED"
        self.assertTrue(api.validate_core_document("Task", task))
        request = _fixture("send-message-request.v1.json")
        request["message"]["message_id"] = request["message"].pop("messageId")
        errors = api.validate_core_document("SendMessageRequest", request)
        self.assertTrue(any("ProtoJSON" in error or "required" in error for error in errors))

    def test_core_rejects_invalid_scalar_and_well_known_types(self):
        cases = [
            ("GetTaskRequest", {"id": "task-1", "historyLength": "oops"}),
            ("ListTasksRequest", {"includeArtifacts": "yes"}),
            ("ListTasksRequest", {"statusTimestampAfter": {"bad": 1}}),
            ("Message", {"messageId": 7, "role": "ROLE_USER", "parts": [{"url": 123}]}),
            ("Message", {"messageId": "m", "role": "ROLE_USER", "parts": [{"raw": "not-base64"}]}),
        ]
        for message_name, document in cases:
            with self.subTest(message_name=message_name, document=document):
                self.assertTrue(api.validate_core_document(message_name, document))

    def test_extension_negative_cases(self):
        task = _fixture("task.v1.json")
        metadata = task["metadata"][URI]
        bad = copy.deepcopy(metadata)
        bad["unknown"] = True
        with self.assertRaises(api.ExtensionValidationError):
            api.validate_extension("taskMetadata", bad)
        bad = copy.deepcopy(metadata)
        bad["projectRef"] = ""
        with self.assertRaises(api.ExtensionValidationError):
            api.validate_extension("taskMetadata", bad)
        bad = copy.deepcopy(metadata)
        bad["execution"]["backendRef"] = "kanban://default"
        with self.assertRaises(api.ExtensionValidationError):
            api.validate_extension("taskMetadata", bad)
        bad = copy.deepcopy(metadata)
        bad["coordinatorRef"] = 7
        with self.assertRaises(api.ExtensionValidationError):
            api.validate_extension("taskMetadata", bad)
        bad = copy.deepcopy(metadata)
        bad["labels"]["kind"] = "epic"
        with self.assertRaises(api.ExtensionValidationError):
            api.validate_extension("taskMetadata", bad)
        bad = copy.deepcopy(metadata)
        bad["labels"]["cron"] = "daily"
        with self.assertRaises(api.ExtensionValidationError):
            api.validate_extension("taskMetadata", bad)
        with self.assertRaises(api.ExtensionValidationError):
            api.validate_extension("sendMessageRequestMetadata", {"tracking": "always"})

    def test_work_item_label_registry_matches_extension_schema(self):
        registry_path = os.path.join(TASK_DIR, "core", "work-item-labels.yaml")
        with open(registry_path, encoding="utf-8") as stream:
            dimensions = (yaml.safe_load(stream) or {}).get("dimensions") or {}
        properties = api.load_extension_schema()["$defs"]["workItemLabels"]["properties"]
        self.assertEqual(set(dimensions), set(properties))
        for name, dimension in dimensions.items():
            if dimension.get("closed"):
                self.assertEqual(dimension["values"], properties[name]["enum"], name)
            else:
                self.assertEqual(dimension["max_items"], properties[name]["maxItems"], name)

    def test_extension_wrong_layer_is_rejected(self):
        request = _fixture("send-message-request.v1.json")
        payload = request["metadata"].pop(URI)
        request["message"].setdefault("metadata", {})[URI] = payload
        with self.assertRaises(api.ExtensionValidationError):
            api.validate_extension_placement("SendMessageRequest", request)

        task = _fixture("task.v1.json")
        payload = task["metadata"].pop(URI)
        task["status"]["metadata"] = {URI: payload}
        with self.assertRaises(api.ExtensionValidationError):
            api.validate_extension_placement("Task", task)

        status_message = _fixture("task.v1.json")["status"]["message"]
        payload = status_message["metadata"].pop(URI)
        status_message["parts"][0]["metadata"] = {URI: payload}
        with self.assertRaises(api.ExtensionValidationError):
            api.validate_extension_placement("TaskStatusMessage", status_message)

    def test_holder_none_and_unknown_cannot_claim_a_ref(self):
        for kind in ("none", "unknown"):
            payload = {"holder": {"kind": kind, "ref": "agent://someone"}, "substate": "unknown"}
            with self.assertRaises(api.ExtensionValidationError):
                api.validate_extension("statusMessageMetadata", payload)
        with self.assertRaises(api.ExtensionValidationError):
            api.validate_extension(
                "statusMessageMetadata",
                {"holder": {"kind": "agent", "ref": "principal://founder"}, "substate": "queued"},
            )
        with self.assertRaises(api.ExtensionValidationError):
            api.validate_extension(
                "statusMessageMetadata",
                {"holder": {"kind": "agent", "ref": "agent://dev-codex"}, "substate": "queued"},
            )
        with self.assertRaises(api.ExtensionValidationError):
            api.validate_extension(
                "statusMessageMetadata",
                {
                    "holder": {"kind": "none"},
                    "substate": "unknown",
                    "nextAction": {"actor": "agent", "label": "Wrong", "guide": "No holder exists"},
                },
            )

    def test_dependency_cycles_are_rejected(self):
        graph = {
            "task://a": ["task://b"],
            "task://b": ["task://c"],
            "task://c": ["task://a"],
        }
        with self.assertRaises(api.ExtensionValidationError):
            api.validate_dependency_graph(graph)
        self.assertEqual(
            api.validate_dependency_graph({"task://a": ["task://b"], "task://b": []}),
            {"task://a": ["task://b"], "task://b": []},
        )
        task = _fixture("task.v1.json")
        task["metadata"][URI]["dependencyTaskRefs"] = ["task://01JTASKP100000000000000001"]
        self.assertIn("Task cannot depend on itself", api.validate_task_document(task))
        task["metadata"][URI]["dependencyTaskRefs"] = ["task://b"]
        errors = api.validate_task_document(task, {"task://b": ["task://01JTASKP100000000000000001"]})
        self.assertTrue(any("dependency cycle" in error for error in errors))

    def test_generated_artifact_integrity(self):
        artifact = api.load_protocol_artifact()
        artifact["messages"]["Task"]["fields"][0]["jsonName"] = "wrong"
        from task.materialize.model.a2a_contract import validate_protocol_artifact

        self.assertIn("generated protocol contractSha256 is invalid", validate_protocol_artifact(artifact))

    def test_brain_cannot_deep_import_task_models(self):
        forbidden = ("task.materialize.model", "task/materialize/model")
        offenders = []
        brain = os.path.join(REPO_DIR, "brain-mcp")
        for root, _, files in os.walk(brain):
            for name in files:
                if not name.endswith(".py"):
                    continue
                path = os.path.join(root, name)
                with open(path, encoding="utf-8") as stream:
                    text = stream.read()
                if any(marker in text for marker in forbidden):
                    offenders.append(os.path.relpath(path, REPO_DIR))
        self.assertEqual(offenders, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
