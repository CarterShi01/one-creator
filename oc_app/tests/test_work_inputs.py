"""Selected context stays bounded, versioned and authorized across handoffs."""

import unittest

from oc_app.modules.work.application.inputs import (
    MAX_INPUTS, WorkInputs, input_budget, normalize_bindings,
)


REF = "project://research/context/interviews/summary.md"
ETAG = "1" * 64


class WorkInputTests(unittest.TestCase):
    def reader(self, binding, budget):
        body = "共享上下文😀"
        data = body.encode("utf-8")
        content = data[:budget].decode("utf-8", errors="ignore")
        return {"content": content, "etag": ETAG, "truncated": len(data) > budget}

    def binding(self, **changes):
        return {"ref": REF, "version": {"etag": ETAG}, "required": True, "usage": "依据", **changes}

    def test_pins_current_version_without_storing_body(self):
        rows = WorkInputs(self.reader).pin([{"ref": REF}])
        self.assertEqual(rows[0]["version"], {"etag": ETAG})
        self.assertNotIn("content", rows[0])

    def test_utf8_budget_exact(self):
        for budget in (0, 1, 2, 3, 5, 6, 24, 262_144):
            with self.subTest(budget=budget):
                result = WorkInputs(self.reader).read(
                    "work://task/1", [self.binding()], byte_budget=budget,
                )
                used = sum(len(row["content"].encode("utf-8")) for row in result["documents"])
                self.assertEqual(used, result["budget"]["content_bytes"])
                self.assertLessEqual(used, budget)
                self.assertEqual(result["complete"], budget >= len("共享上下文😀".encode("utf-8")))

    def test_required_precedes_optional(self):
        rows = [self.binding(ref="project://research/context/optional.md", required=False), self.binding()]
        result = WorkInputs(self.reader).read("work://task/1", rows, byte_budget=19)
        self.assertEqual(result["documents"][0]["ref"], REF)
        self.assertTrue(result["complete"])
        self.assertFalse(result["omissions"][0]["required"])

    def test_changed_version_is_not_latest_success(self):
        def changed(binding, budget):
            return {"etag": "2" * 64, "content": "new secret"}
        result = WorkInputs(changed).read("work://task/1", [self.binding()], byte_budget=100)
        self.assertFalse(result["complete"])
        self.assertEqual(result["omissions"][0]["reason"], "source_changed")
        self.assertEqual(result["documents"], [])
        with self.assertRaisesRegex(RuntimeError, "source_changed"):
            WorkInputs(changed).pin([self.binding()])

    def test_revocation_is_visible_but_no_body(self):
        def denied(binding, budget):
            raise PermissionError("private source title must not be returned")
        result = WorkInputs(denied).read("work://task/1", [self.binding()], byte_budget=100)
        self.assertFalse(result["complete"])
        self.assertNotIn("private source title", str(result))
        with self.assertRaises(PermissionError):
            WorkInputs(denied).pin([self.binding()])

    def test_missing_historical_version(self):
        def gone(binding, budget):
            raise RuntimeError("source_version_unavailable")
        result = WorkInputs(gone).read("work://task/1", [self.binding()], byte_budget=100)
        self.assertEqual(result["omissions"][0]["reason"], "source_version_unavailable")

    def test_32_sources_allowed_33_refused(self):
        rows = [self.binding(ref=f"project://research/context/{index}.md") for index in range(MAX_INPUTS)]
        self.assertEqual(len(normalize_bindings(rows)), 32)
        with self.assertRaises(ValueError):
            normalize_bindings(rows + [self.binding()])

    def test_duplicate_and_unknown_fields_refused(self):
        for rows in ([self.binding(), self.binding()], [self.binding(owner="admin")]):
            with self.assertRaises(ValueError):
                normalize_bindings(rows)

    def test_budget_validation(self):
        for value in (True, -1, 1_048_577, "100"):
            with self.assertRaises(ValueError):
                input_budget(value)
        self.assertEqual(input_budget(1_048_576), 1_048_576)

    def test_unsafe_references_refused(self):
        for ref in ("https://example.com/a", "project://a/context/../secret",
                    "project://a/context/%2e%2e/secret", "project://a/context",
                    "work://task/0/context/notes.md", "team/../admin"):
            with self.subTest(ref=ref), self.assertRaises(ValueError):
                normalize_bindings([{"ref": ref}])

    def test_method_version_is_explicit(self):
        graph = {"graph_id": "g", "node_id": "n", "revision": "1"}
        def reader(binding, budget):
            return {"graph_version": graph, "content": "方法"}
        inputs = WorkInputs(reader)
        pinned = inputs.pin([{"ref": "team/research/interview"}])
        self.assertEqual(pinned[0]["version"], {"graph_version": graph})
        self.assertTrue(inputs.read("work://task/1", pinned, byte_budget=6)["complete"])


if __name__ == "__main__":
    unittest.main()
