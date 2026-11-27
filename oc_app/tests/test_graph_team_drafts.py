"""Typed Team graph draft parsing and closed translation (no I/O)."""

import unittest
from types import SimpleNamespace

from oc_app.bootstrap.graph_team_drafts import draft_commands, parse_graph_draft


def doc(**fields):
    import yaml
    return yaml.safe_dump({"schema": "oc.team-graph-draft/1", **fields})


class GraphDraftTests(unittest.TestCase):
    def test_free_form_draft_keeps_the_code_path(self):
        self.assertIsNone(parse_graph_draft("proposal: write a new skill"))
        self.assertIsNone(parse_graph_draft("::not yaml::\n\t-"))

    def test_closed_schema(self):
        ok = parse_graph_draft(doc(op="add_skill", profile="dev", skill="review-diff",
                                   description="d", instructions="i"))
        self.assertEqual(ok["skill"], "review-diff")
        for bad in (doc(op="delete_profile", profile="dev", description="d"),
                    doc(op="add_skill", profile="dev", description="d", instructions="i"),
                    doc(op="add_skill", profile="Dev!", skill="x", description="d", instructions="i"),
                    doc(op="add_profile", profile="ops2", description="d"),
                    doc(op="update_profile", profile="dev", description="d", binding="x")):
            with self.assertRaises(ValueError):
                parse_graph_draft(bad)

    def test_translation_targets_current_paths(self):
        from contexture.core.graph.errors import GraphError
        members = lambda **kw: SimpleNamespace(children=kw.get("children", ()), skills=kw.get("skills", ()),
            placements=lambda: tuple(("children" if c in kw.get("children", ()) else "skills", i, c)
                                     for i, c in enumerate((*kw.get("children", ()), *kw.get("skills", ())))))
        nodes = {"T": SimpleNamespace(name="team", members=members(children=("D",)), extensions={}),
                 "D": SimpleNamespace(name="dev", members=members(skills=("S",)), extensions={}),
                 "S": SimpleNamespace(name="old", members=None, extensions={})}
        definition = SimpleNamespace(roots=(SimpleNamespace(node_id="T"),), nodes=nodes)
        draft = {"draft_id": "trd_1"}
        add = draft_commands(draft, parse_graph_draft(doc(op="add_skill", profile="dev", skill="new",
                             description="d", instructions="i")), definition)
        self.assertEqual(add[1]["target"], {"parent_id": "D", "slot": "skills", "position": 1})
        upd = draft_commands(draft, parse_graph_draft(doc(op="update_skill", profile="dev", skill="old",
                             description="d2")), definition)
        self.assertEqual((upd[0]["op"], upd[0]["node_id"]), ("update_node", "S"))
        prof = draft_commands(draft, parse_graph_draft(doc(op="add_profile", profile="writer", hand="codex",
                              description="d", instructions="i")), definition)
        self.assertEqual(prof[0]["node"]["extensions"]["one-creator:profile"]["hand"], "codex")
        self.assertIs(prof[0]["node"]["mutable"], True)
        self.assertEqual(prof[1]["target"]["parent_id"], "T")
        with self.assertRaises(GraphError):
            draft_commands(draft, parse_graph_draft(doc(op="add_skill", profile="ghost", skill="x",
                           description="d", instructions="i")), definition)
        with self.assertRaises(GraphError):
            draft_commands(draft, parse_graph_draft(doc(op="add_skill", profile="dev", skill="old",
                           description="d", instructions="i")), definition)

    def test_imported_profile_business_key_survives_readable_native_name(self):
        from contexture.core.graph.errors import GraphError

        binding = SimpleNamespace(as_json=lambda: {"kind": "local", "target": "known-owner"})

        def members(*, children=(), skills=(), tools=()):
            placements = tuple((slot, index, identity)
                               for slot, identities in (("children", children), ("skills", skills), ("tools", tools))
                               for index, identity in enumerate(identities))
            return SimpleNamespace(children=children, skills=skills, tools=tools, placements=lambda: placements)

        nodes = {
            "T": SimpleNamespace(name="team", members=members(children=("P",)), extensions={}),
            "P": SimpleNamespace(
                name="\u9879\u76ee\u63a8\u8fdb\u987e\u95ee",
                members=members(skills=("S",), tools=("R",)),
                extensions={"one-creator:profile": {"profile_id": "oc-project-coach"}},
                instructions="Original literal Profile method",
            ),
            "S": SimpleNamespace(name="guide", members=None, extensions={}, instructions="Original literal guide"),
            "R": SimpleNamespace(name="read", kind="tool", binding=binding, members=None, extensions={}),
        }
        definition = SimpleNamespace(roots=(SimpleNamespace(node_id="T"),), nodes=nodes)
        draft = {"draft_id": "trd_readable"}

        def translate(**fields):
            return draft_commands(draft, parse_graph_draft(doc(profile="oc-project-coach", **fields)), definition)

        for fields, identity in (
            ({"op": "update_profile", "description": "Updated", "instructions": "New Profile method"}, "P"),
            ({"op": "update_skill", "skill": "guide", "description": "Updated", "instructions": "New guide"}, "S"),
        ):
            updated = translate(**fields)[0]
            self.assertEqual(updated["node_id"], identity)
            self.assertEqual(updated["unset_fields"], ["instructions"])
        self.assertEqual(translate(op="add_skill", skill="extra", description="New", instructions="Do it")[1][
            "target"]["parent_id"], "P")
        commands = translate(op="bind_tool", tool="copy-read", binding_of="team/oc-project-coach/read",
                             description="Reuse binding")
        self.assertEqual(commands[0]["node"]["binding"], binding.as_json())
        self.assertEqual(commands[1]["target"]["parent_id"], "P")
        with self.assertRaises(GraphError):
            translate(op="add_profile", hand="codex", description="Duplicate", instructions="No overwrite")


if __name__ == "__main__":
    unittest.main(verbosity=2)
