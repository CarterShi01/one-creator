"""The OC Team export is deterministic, inert, and schema-complete."""

from __future__ import annotations

import json

from oc_app.capabilities.team.declarations import profile_descriptors
from oc_app.capabilities.team.source_pack import build_source_pack, source_pack_digest


def main() -> int:
    first = build_source_pack()
    second = build_source_pack()
    assert first == second
    assert first["format"] == "expertcompose.source-pack.v1"
    assert first["content_sha256"] == source_pack_digest(first)
    assert len(first["roles"]) == len(profile_descriptors())
    assert len(first["messages"]) == len(first["roles"]) + len(first["skills"])
    assert len({item["name"] for item in first["roles"]}) == len(first["roles"])
    assert len({item["name"] for item in first["skills"]}) == len(first["skills"])
    assert all(item["instructions"].strip() for item in first["roles"])
    assert all(item["instructions"].strip() for item in first["skills"])
    assert json.loads(json.dumps(first, ensure_ascii=False)) == first
    print("OC Team source pack: deterministic inert declaration projection pass")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
