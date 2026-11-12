#!/usr/bin/env python3
"""Offline positive and negative checks for four-layer documentation links."""
from pathlib import Path
import runpy
import tempfile
import unittest

from check_current_system_docs import anchors, check_layers, check_links, links


class CurrentSystemDocsTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.write("README.md", "\n".join(
            f"[{layer}](docs/{layer}/README.md)" for layer in ("product", "handbook", "design")
        ))
        for layer in ("product", "handbook", "design"):
            self.write(f"docs/{layer}/README.md", f"# {layer}\n")
        self.product = self.write(
            "docs/product/P-0001-current-system.md",
            "<!-- CAPABILITY-MAP:START -->\n"
            "| Capability | Journey | Contract |\n|---|---|---|\n"
            "| Work | [use](../handbook/README.md#handbook) | [owner](../design/README.md#design) |\n"
            "<!-- CAPABILITY-MAP:END -->\n",
        )

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def test_complete_layers_and_capability_map(self):
        self.assertEqual(check_layers(self.root), [])
        self.assertEqual(check_links(self.root, [self.product]), [])

    def test_missing_layer_navigation_is_rejected(self):
        self.write("README.md", "[product](docs/product/README.md)")
        self.assertTrue(any("missing layer navigation" in error for error in check_layers(self.root)))

    def test_missing_journey_is_rejected(self):
        text = self.product.read_text(encoding="utf-8").replace(
            "[use](../handbook/README.md#handbook)", "not available"
        )
        self.product.write_text(text, encoding="utf-8")
        self.assertTrue(any("lacks handbook" in error for error in check_layers(self.root)))

    def test_duplicate_map_is_rejected(self):
        self.write("docs/product/duplicate.md", self.product.read_text(encoding="utf-8"))
        self.assertTrue(any("exactly one" in error for error in check_layers(self.root)))

    def test_missing_file_and_heading_are_rejected(self):
        source = self.write("README.md", "[bad](missing.md)\n[bad](docs/design/README.md#missing)")
        self.assertEqual(len(check_links(self.root, [source])), 2)

    def test_reference_links_and_code_fences(self):
        source = self.write(
            "README.md",
            "[design][ref]\n[ref]: docs/design/README.md#design\n"
            "```md\n[example](missing.md)\n```\n"
            "~~~md\n[example](missing-again.md)\n~~~\n",
        )
        self.assertEqual(links(source.read_text(encoding="utf-8")), ["docs/design/README.md#design"])
        self.assertEqual(check_links(self.root, [source]), [])

    def test_unicode_repeated_and_explicit_anchors(self):
        self.assertEqual(
            anchors('# Work\n# Work\n# Work-1\n## 用户：`Task`\n<a id="explicit"></a>'),
            {"work", "work-1", "work-1-1", "用户task", "explicit"},
        )

    def test_frontmatter_is_not_a_heading_or_navigation(self):
        text = "---\ntitle: metadata\nsummary: '[not a link](missing.md)'\n---\n# Actual\n"
        self.assertEqual(anchors(text), {"actual"})
        self.assertEqual(links(text), [])

    def test_undefined_reference_link_is_rejected(self):
        source = self.write("README.md", "[Design][missing]")
        self.assertTrue(any("undefined reference" in error for error in check_links(self.root, [source])))

    def test_encoded_path_and_root_relative_links(self):
        self.write("docs/a file.md", "# A file")
        source = self.write(
            "docs/product/README.md",
            "[relative](../a%20file.md#a-file)\n[root](/docs/a%20file.md)\n"
            "[web](https://example.test/missing)\n",
        )
        self.assertEqual(check_links(self.root, [source]), [])

    def test_supplemental_index_only_projects_current_documents(self):
        self.write("docs/current.md", "---\ndoc: runbook\nstatus: current\ntitle: Current\n---\n")
        self.write("docs/history.md", "---\ndoc: runbook\nstatus: superseded\ntitle: History\n---\n")
        generator = runpy.run_path(str(Path(__file__).with_name("gen-design-index.py")))
        content, count = generator["gen_ops"](str(self.root / "docs"))
        self.assertEqual(count, 1)
        self.assertIn("current.md", content)
        self.assertNotIn("history.md", content)


if __name__ == "__main__":
    unittest.main()
