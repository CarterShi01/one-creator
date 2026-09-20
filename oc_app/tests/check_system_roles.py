"""Physical source/deployment directories must not become product Roles."""

from __future__ import annotations

import os
import tempfile
from unittest.mock import patch

from contexture.server import compile_application

from oc_app.bootstrap.application import app


def check() -> None:
    with tempfile.TemporaryDirectory(prefix="oc-system-roles-") as directory, \
            patch.dict(os.environ, {"OC_STORAGE_ROOT": directory}):
        compiled = compile_application(app)
    roots = {card["ref"] for card in compiled.disclosure.skeleton()["roles"]}
    retired = {
        "architecture", "hermes", "distribution", "external",
        "storage", "runner", "cockpit", "operations",
    }
    assert not retired & roots, sorted(retired & roots)
    assert not hasattr(compiled, "operations")
    refs = {ref for ref, _node in compiled.index.walk()}
    leaked = {ref for ref in refs if ref.split("/", 1)[0] in retired}
    assert not leaked, sorted(leaked)


def main() -> int:
    check()
    print("oc_app system Role rollback: no directory-derived capability roots")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
