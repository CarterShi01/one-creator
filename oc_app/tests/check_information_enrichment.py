#!/usr/bin/env python3
"""Focused checks for the Information enrichment stage."""

from pathlib import Path

from oc_app.modules.information.adapters import MaterialExtractorAdapter
from oc_app.modules.information.adapters import material_extractor
from oc_app.modules.information.application import ContentIngressApplication


def main() -> None:
    repo = Path(__file__).resolve().parents[2]
    assert material_extractor.DEFAULT_SKILLS_DIR == (
        repo / "oc_app/modules/information/providers/chubbyskills/upstream"
    )
    assert material_extractor.DEFAULT_SKILLS_DIR.is_dir()

    stage = ContentIngressApplication(MaterialExtractorAdapter())
    result = stage.enrich({
        "text": "原始消息正文",
        "links": [],
        "sender_id": "ou_sender",
    })
    assert result == {"source_text": "原始消息正文", "source_kind": "text"}
    assert "sender_id" not in result
    print("Information enrichment: nested stage and pinned provider PASS")


if __name__ == "__main__":
    main()
