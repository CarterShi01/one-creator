"""Project v2 package -> actual official read-only preview -> Project owner import.

Run after building official/identity. This check intentionally fails, rather than
skips, when that separate package's dependencies/build are unavailable.
"""

from __future__ import annotations

import base64
import json
from pathlib import Path
import subprocess

from oc_app.tests.test_project_universal_resources import ProjectUniversalResourcesTests


ROOT = Path(__file__).resolve().parents[2]
PREVIEW = ROOT / "official" / "identity" / "dist" / "src" / "sharing" / "resource-preview.js"
NODE = """
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
const { resourcePreview } = await import(pathToFileURL(process.argv[1]).href);
const bytes = Buffer.from(readFileSync(0, "utf8"), "base64");
const text = await resourcePreview(bytes, "findings/conclusion.md");
const binary = await resourcePreview(bytes, "interviews/raw.bin");
console.log(JSON.stringify({ text, binary }));
"""


def main() -> int:
    if not PREVIEW.is_file():
        raise RuntimeError("Build official identity with its installed dependencies before this integration check")
    case = ProjectUniversalResourcesTests()
    case.setUp()
    try:
        body = case.write("findings/conclusion.md", "# Conclusion\n\nEvidence survives handoff.\n")
        case.context.record_curation(
            "demo", "findings/conclusion.md", receipt_ref="promotion://approved",
            etag=body["etag"], expected_revision=0, doc_type="finding",
            provenance={"kind": "work_result", "source_refs": ["work://task/42"]})
        case.app.upload_resource(
            "project://demo", ref="interviews/raw.bin",
            content=base64.b64encode(b"\x00\xffraw").decode("ascii"))
        case.app.mkdir_resource("project://demo", path="empty")
        package = case.port.snapshot("demo")
        result = subprocess.run(
            ["node", "--input-type=module", "-e", NODE, str(PREVIEW)],
            cwd=ROOT, input=base64.b64encode(package.data).decode("ascii"),
            text=True, capture_output=True, check=True, encoding="utf-8")
        preview = json.loads(result.stdout)
        assert preview["text"]["kind"] == "project"
        assert preview["text"]["file"]["text"] == "# Conclusion\n\nEvidence survives handoff.\n"
        assert preview["binary"]["file"]["state"] == "binary"
        assert {row["path"] for row in preview["text"]["files"]} == set(package.files)
        owner_preview = case.port.preview(package)
        imported = case.port.commit(package, owner_preview)
        assert imported["status"] == "imported", imported
        metadata = case.app.read_resource_metadata(
            "project://demo-shared", ref="findings/conclusion.md")
        assert metadata["curation"] is None
        assert metadata["provenance"]["lineage"][0]["source_curation"]["receipt_ref"] == "promotion://approved"
        assert case.app.list_resources("project://demo-shared", path="empty")["entries"] == []
    finally:
        case.tearDown()
    print("Project v2 package: actual official preview and untrusted owner roundtrip pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
