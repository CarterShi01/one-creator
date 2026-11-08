"""Static cutover gate: no second Project writer or retired text path."""

from __future__ import annotations

import re
from pathlib import Path


REPO = Path(__file__).resolve().parents[2]
ALLOWED_WRITER = REPO / "distribution" / "client" / "project_binding" / "apply.py"
SOURCE_ROOTS = (REPO / "distribution", REPO / "oc_app", REPO / "frontend")


def _sources():
    for root in SOURCE_ROOTS:
        for path in root.rglob("*"):
            if (not path.is_file() or path.suffix not in {".py", ".sh", ".ts", ".tsx", ".yaml", ".md"}
                    or ".gen" in path.parts or "__pycache__" in path.parts
                    or "tests" in path.parts or "fixture" in path.name.lower()):
                continue
            yield path


def check() -> None:
    assert ALLOWED_WRITER.is_file()
    retired = (
        REPO / "distribution" / "apply" / "project_context.py",
        REPO / "distribution" / "plan" / "project_context.py",
        REPO / "distribution" / "render" / "project_context.py",
        REPO / "oc_app" / "modules" / "project" / "adapters" / "materialization_probe.py",
    )
    assert not [str(path.relative_to(REPO)) for path in retired if path.exists()]
    forbidden_text, writer_hits = [], []
    old_body_key = "head" + "_" + "line"
    for path in _sources():
        text = path.read_text(encoding="utf-8", errors="replace")
        if old_body_key in text or "capture_" + old_body_key in text:
            forbidden_text.append(str(path.relative_to(REPO)))
        if "cmd_" + "join" in text:
            forbidden_text.append(str(path.relative_to(REPO)))
        if path != ALLOWED_WRITER:
            for line_no, line in enumerate(text.splitlines(), 1):
                if (".oc/project" in line
                        and re.search(r"(?:write_text|write_bytes|os\.open|open\s*\(|printf|>\s*)", line)):
                    writer_hits.append(f"{path.relative_to(REPO)}:{line_no}")
        if path.suffix == ".yaml" and "rules_file:" in text and "project_context:" in text:
            forbidden_text.append(str(path.relative_to(REPO)))
    assert not forbidden_text, {"retired_text_paths": sorted(set(forbidden_text))}
    assert not writer_hits, {"extra_project_writers": writer_hits}


def main() -> int:
    check()
    print("project binding writer gate: one writer and retired paths are zero")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
