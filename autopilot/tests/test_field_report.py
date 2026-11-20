"""Redacted Windows observation validation and central-Task handoff."""

from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from oc_autopilot.field_report import (
    load_report,
    render_report,
    report_fingerprint,
    route_report,
    submit_report,
    validate_report,
)


def fixture() -> dict:
    return {
        "schema": "oc.windows-field-observation/1",
        "observation_id": "win-vps-20261111-short-path",
        "observed_at": "2026-11-11T21:30:00+08:00",
        "source": "regression",
        "project": "windows-field-lab",
        "environment": {
            "machine_id": "windows-vps-lab",
            "instance_id": "c660282fa8bffb0bfe3d3d24adbd57c1",
            "oc_app_version": "0.4.2",
            "runtime_release": "0.4.1-56cea698e998",
            "windows_build": "Windows Server 2022 10.0.20348",
            "locale": "zh-CN",
            "architecture": "x64",
            "memory_bytes": 8_589_934_592,
            "free_disk_bytes": 5_143_007_232,
            "defender": "enabled",
            "proxy": "none",
            "agents": [{"product": "Codex", "version": "field-observer"}],
        },
        "observation": {
            "title": "Windows 8.3 path alias must not be treated as a junction",
            "severity": "medium",
            "reproducibility": "always",
            "expected": "A clean native temporary directory is accepted.",
            "actual": "The old gate rejected equivalent short and long path spellings.",
            "steps": ["Run the host suite from a Windows session whose TEMP uses CARTER~1.",
                      "Observe release-descriptor and evidence-root validation."],
            "founder_verdict": "未演练",
            "rollback_impact": "none",
        },
        "evidence": [{"kind": "test-log", "name": "windows-host-tests.txt",
                      "sha256": "a" * 64, "redacted": True}],
        "candidate": {
            "source_revision": "5a9f574c1",
            "app_version": "0.4.2",
            "runtime_release": "0.4.1-56cea698e998",
            "result": "accepted",
            "fixing_commit": "5a9f574c1",
        },
    }


def remote_fixture() -> dict:
    value = copy.deepcopy(fixture())
    value["schema"] = "oc.windows-field-observation/2"
    value["source"] = "onboarding"
    value["environment"]["client_mode"] = "join"
    value["environment"]["instance_id"] = None
    value["observation"]["title"] = "Windows Client joined the central OC"
    value["observation"]["expected"] = (
        "The Windows Client starts in join mode and reaches the central OC over HTTPS."
    )
    value["observation"]["actual"] = (
        "client_mode=join; phase=ready; remote_health=True; direct_mcp=True"
    )
    value["observation"]["steps"] = [
        "Launch the installed Windows Client with an isolated state directory.",
        "Join the central OC and probe its public health and direct MCP setup contract.",
    ]
    return value


class FakeSession:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []
        self.comments: list[dict] = []
        self.source_description = ""
        self.source_execution = {"unattended": False}

    def invoke(self, ref: str, arguments: dict) -> dict:
        self.calls.append((ref, arguments))
        if ref == "work/create-task":
            task_id = "8" if arguments.get("execution_mode") == "automatic" else "7"
            return {"task": {"id": task_id, "ref": f"work://task/{task_id}",
                              "project": arguments["project"]}}
        if ref == "work/get-task":
            return {"task": {"id": arguments["task_id"], "ref": f"work://task/{arguments['task_id']}",
                             "project": arguments["project"],
                             "description": self.source_description,
                             "execution": self.source_execution}}
        if ref == "work/list-comments":
            return {"comments": list(self.comments)}
        if ref == "work/add-comment":
            self.comments.append({"body": arguments["body"]})
            return {"ok": True}
        raise AssertionError(ref)


class FieldReportTest(unittest.TestCase):
    def test_v2_represents_remote_and_unconfigured_clients_without_fake_instance_ids(self):
        remote = validate_report(remote_fixture())
        self.assertIsNone(remote["environment"]["instance_id"])
        self.assertIn("mode `join`; Instance `not-local`", render_report(remote))

        unconfigured = remote_fixture()
        unconfigured["environment"]["client_mode"] = "unconfigured"
        self.assertEqual(validate_report(unconfigured)["environment"]["client_mode"],
                         "unconfigured")

        local = remote_fixture()
        local["environment"]["client_mode"] = "create"
        with self.assertRaisesRegex(ValueError, "本地 instance_id"):
            validate_report(local)

        legacy = fixture()
        legacy["environment"]["instance_id"] = None
        with self.assertRaisesRegex(ValueError, "instance_id"):
            validate_report(legacy)

        invalid = remote_fixture()
        invalid["environment"]["client_mode"] = "relay"
        with self.assertRaisesRegex(ValueError, "client_mode"):
            validate_report(invalid)

    def test_bounded_report_has_stable_issue_fingerprint_and_safe_rendering(self):
        report = validate_report(fixture())
        fingerprint = report_fingerprint(report)
        changed_run = copy.deepcopy(report)
        changed_run["observed_at"] = "2026-11-12T09:00:00+08:00"
        changed_run["environment"]["free_disk_bytes"] -= 1
        self.assertEqual(report_fingerprint(changed_run), fingerprint)
        body = render_report(report)
        self.assertIn(f"OC-FIELD-OBSERVATION: {fingerprint}", body)
        self.assertIn("founder", body.lower())
        self.assertNotIn("credential", body.lower())

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "report.json"
            path.write_text(json.dumps(report), encoding="utf-8")
            self.assertEqual(load_report(path)["observation_id"], report["observation_id"])
            linked = Path(directory) / "linked.json"
            linked.symlink_to(path)
            with self.assertRaisesRegex(ValueError, "非链接"):
                load_report(linked)

    def test_report_rejects_unknown_fields_credentials_and_unredacted_evidence(self):
        safe_wording = fixture()
        safe_wording["observation"]["expected"] = (
            "Complete OAuth without copying a bearer token into the report."
        )
        self.assertEqual(validate_report(safe_wording)["schema"],
                         "oc.windows-field-observation/1")
        extra = fixture()
        extra["transcript"] = "private chat"
        with self.assertRaisesRegex(ValueError, "未允许字段"):
            validate_report(extra)
        secret = fixture()
        secret["observation"]["actual"] = "Authorization: Bearer abc.def.ghi"
        with self.assertRaisesRegex(ValueError, "凭据"):
            validate_report(secret)
        unredacted = fixture()
        unredacted["evidence"][0]["redacted"] = False
        with self.assertRaisesRegex(ValueError, "脱敏"):
            validate_report(unredacted)

    def test_submit_creates_one_manual_digest_bound_task(self):
        session = FakeSession()
        result = submit_report(session, fixture())
        self.assertEqual(result["task_ref"], "work://task/7")
        ref, arguments = session.calls[0]
        self.assertEqual(ref, "work/create-task")
        self.assertEqual((arguments["execution_mode"], arguments["unattended"]), ("manual", False))
        self.assertTrue(arguments["idempotency_key"].endswith(result["fingerprint"]))
        self.assertIn('\"schema\": \"oc.windows-field-observation/1\"', arguments["brief"])
        self.assertNotIn("spec", arguments)
        self.assertNotIn("token", json.dumps(arguments).lower())

        deduped = FakeSession()
        original = deduped.invoke
        deduped.invoke = lambda ref, arguments: ({
            "deduped": True,
            "task": {"id": "7", "ref": "work://task/7", "project": arguments["project"]},
        } if ref == "work/create-task" else original(ref, arguments))
        self.assertTrue(submit_report(deduped, fixture())["deduplicated"])

    def test_submit_to_existing_task_deduplicates_the_same_comment(self):
        session = FakeSession()
        first = submit_report(session, fixture(), task_id="work://task/6")
        second = submit_report(session, fixture(), task_id="6")
        self.assertFalse(first["deduplicated"])
        self.assertTrue(second["deduplicated"])
        self.assertEqual(len(session.comments), 1)
        self.assertEqual(session.calls[0][1]["task_id"], "6")
        with self.assertRaisesRegex(ValueError, "数字 ID"):
            submit_report(FakeSession(), fixture(), task_id="task-seven")

    def test_explicit_route_creates_one_machine_pinned_lab_repair_task(self):
        report = fixture()
        fingerprint = report_fingerprint(report)
        session = FakeSession()
        session.source_description = render_report(report)
        result = route_report(session, report, task_id="work://task/7", machine="machine://linux-fixer",
                              agent="codex", confirmed_fingerprint=fingerprint)
        self.assertEqual((result["source_task_id"], result["repair_task_ref"]),
                         ("7", "work://task/8"))
        ref, arguments = next(row for row in session.calls if row[0] == "work/create-task")
        self.assertEqual(ref, "work/create-task")
        self.assertEqual((arguments["execution_mode"], arguments["unattended"]),
                         ("automatic", True))
        self.assertEqual((arguments["machine"], arguments["agent"]),
                         ("machine://linux-fixer", "codex"))
        self.assertIn(f"OC-FIELD-OBSERVATION: {fingerprint}", arguments["description"])
        self.assertIn("Do not merge", arguments["description"])
        self.assertTrue(arguments["idempotency_key"].endswith(fingerprint))

    def test_route_rejects_unconfirmed_healthy_detached_or_chained_reports(self):
        report = fixture()
        fingerprint = report_fingerprint(report)
        with self.assertRaisesRegex(ValueError, "确认指纹"):
            route_report(FakeSession(), report, task_id="7", machine="machine://fixer",
                         agent="codex", confirmed_fingerprint="0" * 64)

        healthy = fixture()
        healthy["observation"]["severity"] = "none"
        with self.assertRaisesRegex(ValueError, "健康观察"):
            route_report(FakeSession(), healthy, task_id="7", machine="machine://fixer",
                         agent="codex", confirmed_fingerprint=report_fingerprint(healthy))

        detached = FakeSession()
        with self.assertRaisesRegex(ValueError, "精确指纹"):
            route_report(detached, report, task_id="7", machine="machine://fixer",
                         agent="codex", confirmed_fingerprint=fingerprint)

        chained = FakeSession()
        chained.source_execution = {"unattended": True}
        chained.source_description = render_report(report)
        with self.assertRaisesRegex(ValueError, "链式放大"):
            route_report(chained, report, task_id="7", machine="machine://fixer",
                         agent="codex", confirmed_fingerprint=fingerprint)


if __name__ == "__main__":
    unittest.main()
