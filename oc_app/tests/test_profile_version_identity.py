"""Profile pins compare by Profile content when both carry a digest (B3)."""

import unittest

from oc_app.modules.team.api.types import ProfileGraphVersion, same_profile_version


def pin(generation="1", digest="a", **extra):
    value = {"graph_id": "oc.runtime.main", "node_id": "dev", "revision": generation,
             "definition_digest": "sha256:" + generation * 64, "manifest_digest": "sha256:" + generation * 64,
             "generation_uuid": "gen-" + generation, "skill_node_ids": ["s"], "reference": "ref-" + generation}
    if digest is not None:
        value["profile_digest"] = "sha256:" + digest * 64
    value.update(extra)
    return value


class ProfileVersionIdentityTests(unittest.TestCase):
    def test_unrelated_release_keeps_the_same_profile(self):
        self.assertTrue(same_profile_version(pin("1"), pin("2")))
        self.assertFalse(same_profile_version(pin("1", "a"), pin("2", "b")))
        self.assertFalse(same_profile_version(pin("1"), pin("1", node_id="other")))

    def test_without_digests_exact_coordinates_still_rule(self):
        self.assertTrue(same_profile_version(pin("1", None), pin("1", None)))
        self.assertFalse(same_profile_version(pin("1", None), pin("2", None)))
        self.assertFalse(same_profile_version(pin("1"), pin("2", None)))
        self.assertFalse(same_profile_version(None, pin("1")))
        self.assertTrue(same_profile_version(None, None))

    def test_round_trip_and_validation(self):
        value = pin("3")
        self.assertEqual(ProfileGraphVersion.from_dict(value).to_dict(), value)
        self.assertNotIn("profile_digest", ProfileGraphVersion.from_dict(pin("3", None)).to_dict())
        with self.assertRaises(ValueError):
            ProfileGraphVersion.from_dict(pin("3", profile_digest="md5:x"))
        with self.assertRaises(ValueError):
            ProfileGraphVersion.from_dict(pin("3", extra="x"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
