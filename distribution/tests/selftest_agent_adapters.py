"""The Agent kind catalog: validated identity data only, shipped with the Client."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from hands.adapters.catalog import DEFAULT_MANIFEST, adapter, adapters, public_catalog


def _write(directory: str, data: dict) -> Path:
    path = Path(directory) / "adapters.json"
    path.write_text(json.dumps(data))
    return path


class AdapterTests(unittest.TestCase):
    def test_aliases_resolve_to_one_kind(self):
        self.assertEqual(adapter("cc").id, "claude-code")
        self.assertEqual(adapter("github-copilot").id, "copilot")
        self.assertEqual({row.id for row in adapters()}, {"pi", "codex", "claude-code", "copilot"})

    def test_catalog_carries_no_launch_contract(self):
        for row in json.loads(DEFAULT_MANIFEST.read_text())["agents"]:
            self.assertFalse({"strategy", "entrypoint", "harness", "resume", "modules", "extras"} & set(row))
        for row in public_catalog():
            self.assertEqual(row["enroll_command"], "oc enroll --agent " + row["agent"])
            self.assertNotIn("command", row)

    def test_custom_kind_needs_no_code_and_aliases_stay_unique(self):
        data = json.loads(DEFAULT_MANIFEST.read_text())
        custom = dict(data["agents"][-1], id="example", name="example", aliases=[], harnesses=["example"])
        data["agents"].append(custom)
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(adapter("example", _write(tmp, data)).label, custom["label"])
            data["agents"][-1] = dict(custom, name="copilot")
            with self.assertRaisesRegex(ValueError, "ambiguous"):
                adapters(_write(tmp, data))

    def test_unsafe_binary_and_unknown_fields_are_rejected(self):
        for value in ["sh -c", "/tmp/run", "claude;id", "$(id)"]:
            data = json.loads(DEFAULT_MANIFEST.read_text())
            data["agents"][0]["binary"] = value
            with tempfile.TemporaryDirectory() as tmp, self.assertRaises(ValueError):
                adapters(_write(tmp, data))
        data = json.loads(DEFAULT_MANIFEST.read_text())
        data["agents"][0]["entrypoint"] = "pi"
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(ValueError):
            adapters(_write(tmp, data))

    def test_client_release_carries_the_catalog(self):
        from distribution.package.build_client import sources
        payload = sources()
        self.assertIn("hands/adapters/agents.json", payload)
        self.assertIn("hands/adapters/catalog.py", payload)
        self.assertEqual(payload["hands/adapters/agents.json"], DEFAULT_MANIFEST.read_bytes())


if __name__ == "__main__":
    unittest.main()
