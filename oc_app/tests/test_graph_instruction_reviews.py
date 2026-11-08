"""Instruction migration requires explicit typed templates pinned to source bytes."""

from dataclasses import replace
import hashlib
import unittest

from contexture import Role
from contexture.core.graph.errors import GraphError
from contexture.core.graph.model import InstructionTemplate

from oc_app.bootstrap.graph_runtime import (
    GraphRuntimeConfig, InstructionReview, bootstrap_graph,
)
from oc_app.tests.test_graph_bootstrap import compiled, contracts, manifest


def review(text, parts):
    digest = "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()
    return InstructionReview(digest, InstructionTemplate.from_json({"parts": parts}))


def shadow(source, reviews):
    return bootstrap_graph(source, dataset="architecture", config=GraphRuntimeConfig("shadow"),
        manifest=manifest(), contracts=replace(contracts(), instruction_reviews=reviews))


class GraphInstructionReviewTests(unittest.TestCase):
    def test_explicit_typed_translation_preserves_original_inventory(self):
        source = compiled()
        root = review("literal root/procedure", [{"kind": "Text", "text": "literal "},
            {"kind": "NodeRef", "target_id": "stable-procedure"}])
        procedure = review("unchanged", [{"kind": "Text", "text": "unchanged"}])
        result = shadow(source, {"stable-root": root, "stable-procedure": procedure})
        self.assertEqual(result.pending_instruction_reviews, ())
        self.assertEqual(result.lowered.definition.nodes["stable-root"].instruction_template, root.template)
        self.assertIsNone(result.lowered.definition.nodes["stable-root"].instructions)
        self.assertEqual(result.lowered.literal_inventory[0].original_text, "literal root/procedure")
        self.assertTrue(all(item.status == "unreviewed" for item in result.lowered.literal_inventory))
        authored = dict(source.index.walk())["root"]
        assert isinstance(authored, Role)
        self.assertEqual(authored.instructions, "literal root/procedure")

    def test_missing_reviews_are_reported_not_inferred_from_text(self):
        source = compiled()
        self.assertEqual(shadow(source, {}).pending_instruction_reviews,
                         ("stable-root", "stable-procedure"))
        root = review("literal root/procedure", [{"kind": "Text", "text": "literal root/procedure"}])
        result = shadow(source, {"stable-root": root})
        self.assertEqual(result.pending_instruction_reviews, ("stable-procedure",))
        self.assertEqual(result.lowered.definition.nodes["stable-root"].instruction_template, root.template)

    def test_stale_review_refuses_without_rewriting_source(self):
        source = compiled()
        pinned = review("literal root/procedure", [{"kind": "Text", "text": "reviewed"}])
        node = dict(source.index.walk())["root"]
        assert isinstance(node, Role)
        node.instructions = "changed source root/procedure"
        with self.assertRaisesRegex(ValueError, "changed after review"):
            shadow(source, {"stable-root": pinned})
        self.assertEqual(node.instructions, "changed source root/procedure")

    def test_unknown_review_and_dangling_target_do_not_fall_back_to_literals(self):
        source = compiled()
        pinned = review("literal root/procedure", [{"kind": "Text", "text": "reviewed"}])
        with self.assertRaisesRegex(ValueError, "known Role or Skill"):
            shadow(source, {"unknown-id": pinned})
        with self.assertRaises(TypeError):
            shadow(source, {"stable-root": object()})
        missing = review("literal root/procedure", [{"kind": "NodeRef", "target_id": "missing"}])
        with self.assertRaises(GraphError):
            shadow(source, {"stable-root": missing})

    def test_invalid_review_is_not_an_authorization_or_import_string(self):
        with self.assertRaises(ValueError):
            InstructionReview("not-a-digest", InstructionTemplate.from_json(
                {"parts": [{"kind": "Text", "text": "safe"}]}))
        self.assertRaises(TypeError, InstructionReview, "sha256:" + "a" * 64, "module:factory")
