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
        nodes = {"T": SimpleNamespace(name="team", members=members(children=("D",))),
                 "D": SimpleNamespace(name="dev", members=members(skills=("S",))),
                 "S": SimpleNamespace(name="old", members=None)}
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
