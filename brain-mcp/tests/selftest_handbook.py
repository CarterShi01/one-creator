#!/usr/bin/env python3
"""Semantic Catalog contract, privacy, and determinism selftest."""
from __future__ import annotations

import copy
import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMPILER = next(
    path / "compiler"
    for path in (ROOT / "brain-mcp").glob("**/semantic")
    if (path / "compiler" / "catalog.py").is_file()
)
sys.path.insert(0, str(COMPILER))

from catalog import CORE_PATH, build_documents, load_cards, write_or_check  # noqa: E402
from model import validate_card  # noqa: E402


def main() -> int:
    cards, errors = load_cards()
    assert not errors, "\n".join(errors)
    assert len(cards) >= 25, "core catalog must cover the principal concepts"
    assert sum(card["kind"] == "concept" for card in cards) >= 20
    assert any(card["kind"] == "surface" for card in cards)
    # 动态 trace 不是静态语义真相；P14 删除最后一张兼容 trace 后，不要求为 kind 凑卡。
    assert {card["kind"] for card in cards} <= {"concept", "surface", "trace"}
    assert not any(card["kind"] == "action" for card in cards), \
        "executable actions belong to ToolDescriptor/MCP schema, not authored semantic cards"

    package, coverage = build_documents(cards)
    canonical = json.dumps(cards, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    assert package["content_sha256"] == hashlib.sha256(canonical).hexdigest()
    assert coverage["total"] == len(cards)
    assert package["cards"] == sorted(cards, key=lambda card: card["id"])
    assert not write_or_check(check=True), "generated handbook artifacts drifted"

    partner_cards = [card for card in cards if "partner" in card["audiences"]]
    assert all(card["exposure"] != "private" for card in partner_cards)

    private_leak = copy.deepcopy(cards[0])
    private_leak["exposure"] = "private"
    private_leak["audiences"] = ["founder", "partner"]
    assert any("private card" in error for error in validate_card(private_leak))

    body_leak = copy.deepcopy(cards[0])
    body_leak["body"] = "dynamic content"
    assert any("dynamic body" in error for error in validate_card(body_leak))

    huge = copy.deepcopy(cards[0])
    huge["summary"] = "界" * 501
    assert any("500 UTF-8 bytes" in error for error in validate_card(huge))

    package_text = CORE_PATH.read_text(encoding="utf-8").lower()
    for marker in ("api_key", "password", "bearer ", "c:\\users\\", "/home/"):
        assert marker not in package_text, marker

    print(f"PASS semantic handbook {len(cards)} cards")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
