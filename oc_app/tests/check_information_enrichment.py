#!/usr/bin/env python3
"""Focused checks for the Information enrichment stage."""

from oc_app.modules.information.adapters import MaterialExtractorAdapter
from oc_app.modules.information.application import ContentIngressApplication


def main() -> None:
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
