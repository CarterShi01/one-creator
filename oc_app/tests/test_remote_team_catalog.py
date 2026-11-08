"""Out-of-process consumers read the served managed Team, never source (B1)."""

import unittest

from automation.runtime import _team_catalog
from oc_app.capabilities.team.declarations import hand_descriptors
from oc_app.modules.team.adapters.remote_catalog import RemoteProfileCatalog
from oc_app.modules.team.adapters.catalog import ContextureProfileCatalog


def row(name="dev"):
    return {"name": name, "hand": "codex", "project": "one-creator", "division": "", "model": "",
            "description": "d", "execution": {"fallback_hands": []}, "skills": ["s"], "mcp": [],
            "mcp_bindings": [], "plugins": [], "is_orchestrator": False, "compatible_harnesses": [],
            "graph_version": {"graph_id": "oc.runtime.main", "node_id": "n", "revision": "2",
                              "definition_digest": "sha256:" + "a" * 64, "manifest_digest": "sha256:" + "b" * 64,
                              "generation_uuid": "g", "skill_node_ids": ["s"], "reference": "r",
                              "profile_digest": "sha256:" + "c" * 64}}


class RemoteTeamCatalogTests(unittest.TestCase):
    def test_managed_mode_never_rebuilds_team_from_source(self):
        self.assertIsInstance(_team_catalog({}), ContextureProfileCatalog)
        with self.assertRaises(ValueError):  # fail closed without a configured source
            _team_catalog({"OC_GRAPH_MODE": "managed"})
        remote = _team_catalog({"OC_GRAPH_MODE": "managed", "OC_AUTOMATION_TEAM_URL": "http://127.0.0.1:8932",
                                "OC_AUTOMATION_TEAM_TOKEN": "t"})
        self.assertIsInstance(remote, RemoteProfileCatalog)

    def test_profiles_come_from_the_served_roster(self):
        seen = []

        def fetch(url, headers):
            seen.append((url, headers["authorization"]))
            return {"count": 1, "roles": [row()]}
        catalog = RemoteProfileCatalog("http://oc:8932/", "secret", hands=hand_descriptors, fetch=fetch)
        (profile,) = catalog.profiles()
        self.assertEqual(seen, [("http://oc:8932/v1/team/roster", "Bearer secret")])
        self.assertEqual((profile.name, profile.graph_version.revision), ("dev", "2"))
        self.assertEqual(profile.to_dict()["graph_version"], row()["graph_version"])
        self.assertTrue(catalog.hands())

    def test_transport_and_contract_errors_fail_closed(self):
        def down(url, headers):
            raise OSError("refused")
        with self.assertRaisesRegex(RuntimeError, "team_source_unavailable"):
            RemoteProfileCatalog("http://oc", "t", hands=hand_descriptors, fetch=down).profiles()
        unpinned = {k: v for k, v in row().items() if k != "graph_version"}
        with self.assertRaisesRegex(RuntimeError, "team_source_invalid"):
            RemoteProfileCatalog("http://oc", "t", hands=hand_descriptors,
                                 fetch=lambda u, h: {"roles": [unpinned]}).profiles()


if __name__ == "__main__":
    unittest.main(verbosity=2)
